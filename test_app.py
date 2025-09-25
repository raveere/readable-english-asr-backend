# test_app.py
import asyncio
import websockets
import json
import numpy as np
import base64
import io
import wave

async def test_websocket_connection():
    uri = "ws://localhost:8000/ws/asr"
    
    try:
        async with websockets.connect(uri) as websocket:
            print("✓ Connected to WebSocket")
            
            # 1. Send initial configuration
            config = {
                "mode": "decode",
                "expected_content": ["hello", "world", "test"],
                "metadata": {"test": True}
            }
            
            await websocket.send(json.dumps(config))
            print(f"✓ Sent config: {config['mode']} mode with {len(config['expected_content'])} words")
            
            # 2. Wait for session creation response
            response = await websocket.recv()
            session_data = json.loads(response)
            print(f"✓ Session created: {session_data}")
            
            # 3. Generate fake audio data (1 second of silence at 16kHz)
            sample_rate = 16000
            duration = 1.0
            audio = np.zeros(int(sample_rate * duration), dtype=np.int16)
            
            # Add a simple tone to make it non-silent
            frequency = 440  # A4 note
            t = np.linspace(0, duration, int(sample_rate * duration))
            audio = (0.3 * 32767 * np.sin(2 * np.pi * frequency * t)).astype(np.int16)
            
            # 4. Send audio data as bytes
            audio_bytes = audio.tobytes()
            print(f"✓ Sending {len(audio_bytes)} bytes of audio data")
            
            # Send in chunks to simulate streaming
            chunk_size = 3200  # 100ms chunks at 16kHz
            for i in range(0, len(audio_bytes), chunk_size):
                chunk = audio_bytes[i:i+chunk_size]
                await websocket.send(chunk)
                await asyncio.sleep(0.01)  # Small delay between chunks
            
            print("✓ Audio data sent")
            
            # 5. Send end utterance signal
            end_msg = {"type": "end_utterance"}
            await websocket.send(json.dumps(end_msg))
            print("✓ Sent end utterance signal")
            
            # 6. Try to get results (with timeout)
            try:
                result = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                print(f"✓ Received result: {result}")
            except asyncio.TimeoutError:
                print("⚠ No result received (expected - ASR engine not fully implemented)")
            
            # 7. Get status
            status_msg = {"type": "get_status"}
            await websocket.send(json.dumps(status_msg))
            
            try:
                status = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                print(f"✓ Status: {status}")
            except asyncio.TimeoutError:
                print("⚠ No status received")
                
    except ConnectionRefusedError:
        print("✗ Could not connect - is the server running?")
    except Exception as e:
        print(f"✗ Error: {e}")

async def test_rest_endpoints():
    import aiohttp
    
    async with aiohttp.ClientSession() as session:
        # Test health endpoint
        async with session.get('http://localhost:8000/health/') as resp:
            data = await resp.json()
            print(f"✓ Health check: {data}")
        
        # Test status endpoint
        async with session.get('http://localhost:8000/api/v1/status') as resp:
            data = await resp.json()
            print(f"✓ API Status: {data}")

async def main():
    print("Testing Readable English ASR Backend\n")
    print("=" * 50)
    
    # Test REST endpoints first
    print("\n1. Testing REST endpoints:")
    await test_rest_endpoints()
    
    # Test WebSocket
    print("\n2. Testing WebSocket connection:")
    await test_websocket_connection()
    
    print("\n" + "=" * 50)
    print("\nTest complete!")
    print("\nNote: Full ASR functionality requires:")
    print("- Acoustic models (conformer_ctc.onnx)")
    print("- Syllable detection model (syllable_lstm.pt)")
    print("- CMU dictionary (cmudict.txt)")
    print("- Complete implementation of ASREngine.process_audio()")

if __name__ == "__main__":
    asyncio.run(main())