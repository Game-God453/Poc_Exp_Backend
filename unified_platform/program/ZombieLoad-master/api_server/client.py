#!/usr/bin/env python3
"""
ZombieLoad WebSocket客户端示例
用于测试和调试WebSocket接口
"""

import asyncio
import json
import sys
import websockets
from datetime import datetime


class ZombieLoadClient:
    def __init__(self, uri="ws://localhost:3030/attack"):
        self.uri = uri
        self.websocket = None
        self.running = False

    async def connect(self):
        """连接到WebSocket服务器"""
        try:
            self.websocket = await websockets.connect(self.uri)
            print(f"✓ Connected to {self.uri}")
            self.running = True
        except Exception as e:
            print(f"✗ Connection failed: {e}")
            self.running = False
            return False
        return True

    async def disconnect(self):
        """断开连接"""
        if self.websocket:
            await self.websocket.close()
            self.running = False
            print("✓ Disconnected")

    async def send_message(self, message: dict):
        """发送消息到服务器"""
        if not self.websocket:
            print("✗ Not connected")
            return False
        
        try:
            await self.websocket.send(json.dumps(message))
            print(f"→ Sent: {message}")
            return True
        except Exception as e:
            print(f"✗ Send failed: {e}")
            return False

    async def receive_messages(self):
        """接收并处理来自服务器的消息"""
        if not self.websocket:
            return
        
        try:
            async for raw_message in self.websocket:
                try:
                    message = json.loads(raw_message)
                    self.handle_message(message)
                except json.JSONDecodeError:
                    print(f"← [INVALID JSON] {raw_message}")
        except websockets.exceptions.ConnectionClosed:
            self.running = False
            print("✗ Connection closed by server")
        except Exception as e:
            print(f"✗ Error receiving: {e}")
            self.running = False

    def handle_message(self, message: dict):
        """处理接收到的消息"""
        msg_type = message.get('type', 'unknown')
        timestamp = message.get('timestamp', '')
        
        # 格式化时间戳
        time_str = f"[{timestamp[:19]}]" if timestamp else "[unknown time]"
        
        if msg_type == 'phase_start':
            phase = message.get('phase', '?')
            phase_id = message.get('phase_id', '?')
            msg = message.get('message', '')
            print(f"← {time_str} [PHASE {phase_id}] {phase.upper()}: {msg}")
        
        elif msg_type == 'histogram_update':
            char = message.get('char', '?')
            count = message.get('count', 0)
            histogram = message.get('histogram', {})
            
            # 简单的直方图显示
            max_count = max(histogram.values()) if histogram else 1
            bar_length = min(60, max(1, count * 60 // max_count)) if max_count > 0 else 0
            bar = '█' * bar_length
            
            print(f"← {time_str} [LEAK] {char}: {count:6d} {bar}")
        
        elif msg_type == 'log':
            msg_text = message.get('message', '')
            print(f"← {time_str} [LOG] {msg_text}")
        
        elif msg_type == 'error':
            error_msg = message.get('message', 'Unknown error')
            print(f"← {time_str} [ERROR] {error_msg}")
        
        elif msg_type == 'attack_complete':
            success = message.get('success', False)
            return_code = message.get('return_code', '?')
            status = "SUCCESS ✓" if success else f"FAILED (code {return_code})"
            print(f"← {time_str} [COMPLETE] {status}")
            
            # 显示最终直方图
            final_hist = message.get('final_histogram', {})
            if final_hist:
                print("\n=== Final Histogram ===")
                max_count = max(final_hist.values()) if final_hist else 1
                for char in sorted(final_hist.keys()):
                    count = final_hist[char]
                    bar_length = min(60, max(1, count * 60 // max_count)) if max_count > 0 else 0
                    bar = '█' * bar_length
                    print(f"  {char}: {count:6d} {bar}")
        
        elif msg_type == 'info':
            info_msg = message.get('message', '')
            print(f"← {time_str} [INFO] {info_msg}")
        
        else:
            # 其他类型的消息
            print(f"← {time_str} [{msg_type.upper()}] {json.dumps(message, ensure_ascii=False)}")

    async def start_attack(self, variant="variant3_windows", cpu_affinity=0, args=None):
        """启动攻击"""
        message = {
            "action": "start",
            "config": {
                "variant": variant,
                "cpu_affinity": cpu_affinity,
                "args": args or []
            }
        }
        await self.send_message(message)

    async def stop_attack(self):
        """停止攻击"""
        message = {"action": "stop"}
        await self.send_message(message)

    async def run_interactive(self):
        """交互式命令行"""
        if not await self.connect():
            return
        
        # 启动接收消息的异步任务
        receive_task = asyncio.create_task(self.receive_messages())
        
        print("\nZombieLoad WebSocket Client")
        print("Commands:")
        print("  start [variant] [cpu_id]         - Start attack (default: variant3_windows, cpu 0)")
        print("  stop                              - Stop attack")
        print("  exit                              - Disconnect and exit")
        print("  help                              - Show this help")
        print("")
        
        try:
            while self.running:
                try:
                    # 获取用户输入（非阻塞）
                    cmd_input = await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(None, input, "→ "),
                        timeout=0.5
                    )
                    
                    parts = cmd_input.strip().split()
                    if not parts:
                        continue
                    
                    cmd = parts[0].lower()
                    
                    if cmd == 'start':
                        variant = parts[1] if len(parts) > 1 else "variant3_windows"
                        cpu_id = int(parts[2]) if len(parts) > 2 else 0
                        await self.start_attack(variant=variant, cpu_affinity=cpu_id)
                    
                    elif cmd == 'stop':
                        await self.stop_attack()
                    
                    elif cmd == 'exit' or cmd == 'quit':
                        await self.stop_attack()
                        break
                    
                    elif cmd == 'help':
                        print("Commands:")
                        print("  start [variant] [cpu_id]     - Start attack (default: variant3_windows, cpu 0)")
                        print("  stop                          - Stop attack")
                        print("  exit                          - Disconnect and exit")
                        print("  help                          - Show this help")
                    
                    else:
                        print(f"Unknown command: {cmd}")
                
                except asyncio.TimeoutError:
                    # 继续接收消息，不阻塞输入
                    continue
        
        except KeyboardInterrupt:
            print("\nInterrupted by user")
            await self.stop_attack()
        
        finally:
            receive_task.cancel()
            try:
                await receive_task
            except asyncio.CancelledError:
                pass
            await self.disconnect()

    async def run_automated(self, variant="variant3_windows", cpu_affinity=0, duration=None):
        """自动化运行：启动攻击，等待数据，然后停止"""
        if not await self.connect():
            return
        
        # 启动接收消息的异步任务
        receive_task = asyncio.create_task(self.receive_messages())
        
        try:
            # 启动攻击
            await self.start_attack(variant=variant, cpu_affinity=cpu_affinity)
            
            # 等待指定时间或用户按Ctrl+C
            if duration:
                await asyncio.sleep(duration)
            else:
                # 等待直到按Ctrl+C或连接断开
                while self.running:
                    await asyncio.sleep(0.1)
        
        except KeyboardInterrupt:
            print("\nInterrupted by user")
        
        finally:
            if self.running:
                await self.stop_attack()
            receive_task.cancel()
            try:
                await receive_task
            except asyncio.CancelledError:
                pass
            await self.disconnect()


async def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="ZombieLoad WebSocket Client"
    )
    parser.add_argument(
        "--uri",
        default="ws://localhost:3030/attack",
        help="WebSocket server URI (default: ws://localhost:3030/attack)"
    )
    parser.add_argument(
        "--variant",
        default="variant3_windows",
        help="ZombieLoad variant (default: variant3_windows)"
    )
    parser.add_argument(
        "--cpu",
        type=int,
        default=0,
        help="CPU core affinity (default: 0)"
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Run in automatic mode (starts attack and waits)"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=None,
        help="Duration in seconds (for --auto mode)"
    )
    
    args = parser.parse_args()
    
    client = ZombieLoadClient(uri=args.uri)
    
    if args.auto:
        # 自动化模式
        await client.run_automated(
            variant=args.variant,
            cpu_affinity=args.cpu,
            duration=args.duration
        )
    else:
        # 交互式模式
        await client.run_interactive()


if __name__ == "__main__":
    asyncio.run(main())
