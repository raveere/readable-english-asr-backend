# test_websocket.py
import asyncio
import websockets
import json

async def test():
    async with websockets.connect("ws://localhost:8000/ws/asr") as ws:
        # Send config
        config = {
            "mode": "decode",
            "expected_content": ["hello", "world"],
            "metadata": {}
        }
        await ws.send(json.dumps(config))
        
        # Get response
        response = await ws.recv()
        print(f"Response: {response}")

asyncio.run(test())