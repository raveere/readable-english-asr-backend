# test_real_audio.py
import asyncio
import websockets
import json
import pyaudio
import numpy as np
import sys

async def stream_with_feedback():
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 16000
    CHUNK = 1024
    
    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)
    
    uri = "ws://localhost:8000/ws/asr"
    async with websockets.connect(uri) as websocket:
        # Send config
        config = {"mode": "decode", "expected_content": ["navigating", "exploration", "opportunities", "compass", "interests", "understanding", "research", "motivated", "objectives","journey","thumb"]}
        await websocket.send(json.dumps(config))
        response = await websocket.recv()
        print(f"Connected: {json.loads(response)['session_id']}")
        
        print("\n🎤 STREAMING - Speak now (Ctrl+C to stop)")
        print("Press Enter for instant result or wait for automatic processing\n")
        
        try:
            chunks_sent = 0
            while True:
                # Read audio
                data = stream.read(CHUNK, exception_on_overflow=False)
                await websocket.send(data)
                
                # Show activity with NaN check
                audio = np.frombuffer(data, dtype=np.int16)
                volume_value = np.sqrt(np.mean(audio**2))
                volume = 0 if np.isnan(volume_value) else int(volume_value)
                bar = "█" * min(50, volume // 50)
                print(f"Streaming: {bar} (chunks sent: {chunks_sent})", end='\r')
                chunks_sent += 1
                
        except KeyboardInterrupt:
            print("\n\nSending end signal...")
            await websocket.send(json.dumps({"type": "end_utterance"}))
            result = await websocket.recv()
            print(f"Result: {result}")
    
    stream.close()
    p.terminate()

asyncio.run(stream_with_feedback())