"""
BPI Backend Service Test Client

This client demonstrates how to interact with the BPI attack service
via HTTP and WebSocket interfaces.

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
API_BASE_URL = "http://localhost:3031"
WS_URL = "ws://localhost:3031/attack"

class BPITestClient:
    """Test client for BPI backend service"""
    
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
    
    # =====================================================================
    # HTTP Endpoints
    # =====================================================================
    
    async def test_status(self):
        """Test /status endpoint"""
        print("Testing GET /status...")
        async with self.session.get(f"{self.api_url}/status") as resp:
            data = await resp.json()
            print(f"Status: {data['status']}")
            print(f"Message: {data['message']}")
            print(f"Processor: {data.get('processor_arch', 'unknown')}")
            print()
            return data
    
    async def test_metadata(self):
        """Test /metadata endpoint"""
        print("Testing GET /metadata...")
        async with self.session.get(f"{self.api_url}/metadata") as resp:
            data = await resp.json()
            print(f"OS: {data['os']}")
            print(f"Arch: {data['arch']}")
            print(f"CPU: {data['cpu']}")
            print()
            return data
    
    async def test_config(self):
        """Test /config endpoint"""
        print("Testing GET /config...")
        async with self.session.get(f"{self.api_url}/config") as resp:
            data = await resp.json()
            print(json.dumps(data, indent=2))
            print()
            return data
    
    async def test_health(self):
        """Test /health endpoint"""
        print("Testing GET /health...")
        async with self.session.get(f"{self.api_url}/health") as resp:
            data = await resp.json()
            print(f"Healthy: {data['healthy']}")
            print()
            return data
    
    async def test_start_attack(self, instruction_type: Optional[str] = None):
        """Test POST /attack/start endpoint"""
        print(f"Testing POST /attack/start (instruction_type={instruction_type})...")
        params = {}
        if instruction_type:
            params["instruction_type"] = instruction_type
        
        async with self.session.post(f"{self.api_url}/attack/start", params=params) as resp:
            data = await resp.json()
            print(f"Status: {data['status']}")
            print(f"Message: {data.get('message', 'OK')}")
            print()
            return data
    
    async def test_stop_attack(self):
        """Test POST /attack/stop endpoint"""
        print("Testing POST /attack/stop...")
        async with self.session.post(f"{self.api_url}/attack/stop") as resp:
            data = await resp.json()
            print(f"Status: {data['status']}")
            print()
            return data
    
    async def test_reset_attack(self):
        """Test POST /attack/reset endpoint"""
        print("Testing POST /attack/reset...")
        async with self.session.post(f"{self.api_url}/attack/reset") as resp:
            data = await resp.json()
            print(f"Status: {data['status']}")
            print()
            return data
    
    async def test_results(self):
        """Test GET /attack/results endpoint"""
        print("Testing GET /attack/results...")
        try:
            async with self.session.get(f"{self.api_url}/attack/results") as resp:
                data = await resp.json()
                print(f"Status: {data['status']}")
                print(f"Total time: {data.get('total_time_seconds', 0)}s")
                if data.get('instruction_results'):
                    print("Instruction results:")
                    for instr, results in data['instruction_results'].items():
                        print(f"  {instr}: {results}")
                print()
                return data
        except Exception as e:
            print(f"Error: {e}")
            print()
            return None
    
    # =====================================================================
    # WebSocket Endpoint
    # =====================================================================
    
    async def test_websocket(self, attack_duration: int = 100):
        """Test WebSocket endpoint with attack start/stop"""
        print(f"Testing WebSocket endpoint (duration={attack_duration}s)...")
        
        try:
            async with websockets.connect(
                self.ws_url,
                ping_interval=None,
            ) as websocket:
                print(f"Connected to {self.ws_url}")
                
                # Start attack
                print("Sending 'start' command...")
                await websocket.send(json.dumps({
                    "action": "start",
                    "config": {
                        "instruction_type": "jump",
                        "custom_args": ["0"]
                    }
                }))
                
                # Receive messages for specified duration
                start_time = asyncio.get_event_loop().time()
                while asyncio.get_event_loop().time() - start_time < attack_duration:
                    try:
                        msg = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                        data = json.loads(msg)
                        msg_type = data.get("type", "unknown")
                        
                        if msg_type == "error":
                            print(f"  [ERROR] {data.get('message', '')}")
                        elif msg_type == "phase_start":
                            print(f"  [PHASE] {data['phase']} started")
                        elif msg_type == "phase_complete":
                            print(f"  [PHASE] {data['phase']} completed in {data['result']['time_seconds']}s")
                        elif msg_type == "instruction_results":
                            print(f"  [RESULTS] {data['instruction_type']}: {data['results']}")
                        elif msg_type == "status_message":
                            print(f"  [STATUS] {data.get('message', '')}")
                        else:
                            print(f"  [{msg_type}] {json.dumps(data)[:80]}...")
                    
                    except asyncio.TimeoutError:
                        pass
                
                # Stop attack
                print("Sending 'stop' command...")
                await websocket.send(json.dumps({"action": "stop"}))
                
                # Receive final messages
                try:
                    for _ in range(5):
                        msg = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                        data = json.loads(msg)
                        if data.get("type") == "attack_complete":
                            print(f"  [COMPLETE] Attack finished successfully={data.get('success')}")
                except asyncio.TimeoutError:
                    pass
                
                print()
        
        except Exception as e:
            print(f"WebSocket error: {e}")
            print()

async def run_http_tests():
    """Run all HTTP endpoint tests"""
    print("=" * 70)
    print("BPI Backend HTTP Tests")
    print("=" * 70)
    print()
    
    async with BPITestClient() as client:
        await client.test_health()
        await client.test_status()
        await client.test_metadata()
        await client.test_config()
        
        # Note: Don't actually start attack in test to avoid timeouts
        # await client.test_start_attack()
        # await client.test_stop_attack()
        # await client.test_results()

async def run_ws_tests():
    """Run WebSocket endpoint tests"""
    print("=" * 70)
    print("BPI Backend WebSocket Tests")
    print("=" * 70)
    print()
    
    client = BPITestClient()
    await client.test_websocket(attack_duration=100)

async def main():
    parser = argparse.ArgumentParser(description="BPI Backend Test Client")
    parser.add_argument("--mode", choices=["http", "ws", "both"], default="both",
                       help="Test mode (default: both)")
    parser.add_argument("--url", default=API_BASE_URL,
                       help=f"API base URL (default: {API_BASE_URL})")
    parser.add_argument("--ws-url", default=WS_URL,
                       help=f"WebSocket URL (default: {WS_URL})")
    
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
