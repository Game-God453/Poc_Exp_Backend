import asyncio
import websockets
import json

async def test_attack():
    uri = "ws://127.0.0.1:3030/attack"
    try:
        async with websockets.connect(uri, ping_interval=None) as websocket:
            print("Connected to WebSocket.")
            
            # Send start command
            start_cmd = {"action": "start"}
            await websocket.send(json.dumps(start_cmd))
            print(f"Sent: {start_cmd}")
            
            # Listen for messages for a short duration
            count = 0
            while count < 100: # Just get the first 10 messages to verify
                try:
                    response = await asyncio.wait_for(websocket.recv(), timeout=600.0)
                    data = json.loads(response)
                    print(f"Received: {json.dumps(data, indent=2, ensure_ascii=False)}")
                    count += 1
                except asyncio.TimeoutError:
                    print("Timeout waiting for message.")
                    break
                    
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_attack())