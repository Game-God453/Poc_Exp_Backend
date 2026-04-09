"""
GhostRace Backend Service Test Client

Usage:
    python test_client.py --mode http     # Test HTTP endpoints
    python test_client.py --mode ws       # Test WebSocket endpoint
    python test_client.py --mode both     # Test both (default)
"""

import asyncio
import json
import argparse
import sys
from typing import Optional
import aiohttp
import websockets

# Configuration
API_BASE_URL = "http://localhost:3033"
WS_URL = "ws://localhost:3033/attack"

class GhostRaceTestClient:
    def __init__(self, api_url: str = API_BASE_URL, ws_url: str = WS_URL):
        self.api_url = api_url
        self.ws_url = ws_url
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def test_status(self):
        print("Testing GET /status...")
        async with self.session.get(f"{self.api_url}/status") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_metadata(self):
        print("Testing GET /metadata...")
        async with self.session.get(f"{self.api_url}/metadata") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_config(self):
        print("Testing GET /config...")
        async with self.session.get(f"{self.api_url}/config") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_health(self):
        print("Testing GET /health...")
        async with self.session.get(f"{self.api_url}/health") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_start_attack(self, custom_args: Optional[list] = None):
        print("Testing POST /attack/start...")
        params = {}
        if custom_args is not None:
            params["custom_args"] = custom_args
        async with self.session.post(f"{self.api_url}/attack/start", params=params) as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_stop_attack(self):
        print("Testing POST /attack/stop...")
        async with self.session.post(f"{self.api_url}/attack/stop") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_reset_attack(self):
        print("Testing POST /attack/reset...")
        async with self.session.post(f"{self.api_url}/attack/reset") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_results(self):
        print("Testing GET /attack/results...")
        async with self.session.get(f"{self.api_url}/attack/results") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data

    async def test_websocket(self, attack_duration: int = 30):
        print(f"Testing WebSocket endpoint (duration={attack_duration}s)...")
        try:
            async with websockets.connect(self.ws_url, ping_interval=None) as websocket:
                print(f"Connected to {self.ws_url}")

                # Start attack (no instruction types for GhostRace)
                await websocket.send(json.dumps({
                    "action": "start",
                    "config": {
                        "custom_args": []
                    }
                }))

                start_time = asyncio.get_event_loop().time()
                while asyncio.get_event_loop().time() - start_time < attack_duration:
                    try:
                        msg = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                        data = json.loads(msg)
                        print(f"WS: {json.dumps(data)}")
                    except asyncio.TimeoutError:
                        pass

                await websocket.send(json.dumps({"action": "stop"}))
                print("Sent stop command")

        except Exception as e:
            print(f"WebSocket error: {e}")


async def run_http_tests():
    print("=" * 60)
    print("GhostRace Backend HTTP Tests")
    print("=" * 60)
    print()
    async with GhostRaceTestClient() as client:
        await client.test_health()
        await client.test_status()
        await client.test_metadata()
        await client.test_config()
        # Do not auto-start attack by default


async def run_ws_tests():
    print("=" * 60)
    print("GhostRace Backend WebSocket Tests")
    print("=" * 60)
    print()
    client = GhostRaceTestClient()
    await client.test_websocket(attack_duration=30)


async def main():
    parser = argparse.ArgumentParser(description="GhostRace Backend Test Client")
    parser.add_argument("--mode", choices=["http", "ws", "both"], default="both")
    parser.add_argument("--url", default=API_BASE_URL)
    parser.add_argument("--ws-url", default=WS_URL)
    args = parser.parse_args()

    try:
        if args.mode in ["http", "both"]:
            await run_http_tests()
        if args.mode in ["ws", "both"]:
            await run_ws_tests()
    except Exception as e:
        print(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
