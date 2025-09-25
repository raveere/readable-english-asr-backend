# test_sentences.py
import asyncio
import websockets
import json
import pyaudio
import numpy as np

async def test_with_sentences():
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 16000
    CHUNK = 1024
    
    # Your reference sentences
    sentences = [
        "Navigating through the complexities of high school can be challenging, as students must balance their studies, extracurricular activities, and social lives.",
        "Exploration is not just for scientists or adventurers; it also involves discovering new ideas and perspectives in the classroom."
    ]
    
    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    uri = "ws://localhost:8000/ws/asr"
    async with websockets.connect(uri) as websocket:
        # Vocabulary mode with expected sentences
        config = {
            "mode": "vocabulary",
            "expected_content": sentences,
            "metadata": {"test_type": "sentence_reading"}
        }
        await websocket.send(json.dumps(config))
        response = await websocket.recv()
        session_id = json.loads(response)['session_id']
        
        print(f"Connected: {session_id}\n")
        print("📖 READING TEST - Please read these sentences:\n")
        print("-" * 60)
        for i, sentence in enumerate(sentences, 1):
            print(f"{i}. {sentence}\n")
        print("-" * 60)
        print("\n🎤 Start reading now (Ctrl+C when done)\n")
        
        # Track what's been transcribed
        transcribed_text = []
        
        async def receive_results():
            while True:
                try:
                    msg = await asyncio.wait_for(websocket.recv(), timeout=0.1)
                    data = json.loads(msg)
                    if data.get('type') == 'partial_result':
                        result = data.get('result', {})
                        text = result.get('text', '')
                        if text and text not in transcribed_text:  # Avoid duplicates
                            transcribed_text.append(text)
                            # Show live transcription
                            print(f"\r📝 Live: {text[-50:]}", end='', flush=True)
                except asyncio.TimeoutError:
                    pass
                except Exception as e:
                    break
        
        receive_task = asyncio.create_task(receive_results())
        
        try:
            chunks_sent = 0
            silence_count = 0
            
            while True:
                data = stream.read(CHUNK, exception_on_overflow=False)
                await websocket.send(data)
                
                # Show progress with NaN handling
                audio = np.frombuffer(data, dtype=np.int16)
                volume_value = np.sqrt(np.mean(audio**2))
                volume = 0 if np.isnan(volume_value) else int(volume_value)
                
                if volume > 100:  # Speaking
                    bar = "█" * min(20, volume // 100)
                    print(f"\rVolume: {bar} Speaking...", end='', flush=True)
                    silence_count = 0
                else:
                    silence_count += 1
                    if silence_count % 50 == 0:  # Every ~3 seconds of silence
                        print(f"\r[Listening... {chunks_sent * CHUNK / RATE:.1f}s]", end='', flush=True)
                
                chunks_sent += 1
                    
        except KeyboardInterrupt:
            print("\n\n📊 RESULTS:")
            print("-" * 60)
            
            # Send end signal
            await websocket.send(json.dumps({"type": "end_utterance"}))
            
            # Get final result
            try:
                final = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                result = json.loads(final)
                if result.get('type') == 'final_result':
                    final_text = result.get('result', {}).get('text', '')
                    if final_text:
                        print(f"Final: {final_text}")
            except:
                pass
            
            # Show all transcribed text
            all_transcribed = ' '.join(transcribed_text)
            if all_transcribed:
                print(f"\nComplete transcription:\n{all_transcribed}\n")
                print(f"Total transcribed: {len(all_transcribed.split())} words")
                print(f"Expected: {sum(len(s.split()) for s in sentences)} words")
            
            receive_task.cancel()
    
    stream.close()
    p.terminate()

if __name__ == "__main__":
    asyncio.run(test_with_sentences())