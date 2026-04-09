"""
BPI (Branch Privilege Injection / CVE-2024-45332) Attack Service Backend
Provides HTTP and WebSocket APIs for coordinating BPI exploit execution and real-time monitoring
(精准对齐VMScape的技术路线和消息格式)
"""

import asyncio
import json
import logging
import datetime
import platform
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import pexpect

from config import config, AttackInstructionType
from bpi_attack import BPIAttackExecutor

# Configure logging (对齐VMScape)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# FastAPI app (对齐VMScape的标题和版本)
app = FastAPI(
    title="BPI Attack Service API", 
    version="1.0.0",
    description="HTTP + WebSocket API for BPI (CVE-2024-45332) exploit execution"
)

# Enable CORS for frontend interface (对齐VMScape)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state (对齐VMScape的全局变量)
attack_executor: BPIAttackExecutor = None
active_websockets: List[WebSocket] = []
attack_lock = asyncio.Lock()

def get_timestamp() -> str:
    """Get current timestamp in ISO format (对齐VMScape)"""
    return datetime.datetime.utcnow().isoformat() + "Z"

async def broadcast_message(msg: Dict[str, Any]):
    """Broadcast message to all connected WebSocket clients (对齐VMScape)"""
    disconnected = []
    for ws in active_websockets.copy():
        try:
            await ws.send_json(msg)
        except Exception as e:
            logger.error(f"Failed to send message to WebSocket: {e}")
            disconnected.append(ws)
    
    # Remove disconnected clients
    for ws in disconnected:
        if ws in active_websockets:
            active_websockets.remove(ws)

# ============================================================================
# HTTP Endpoints
# ============================================================================

@app.get("/status")
async def get_status():
    """
    Get service status (对齐VMScape的/status接口)
    
    Returns:
        Current status of the BPI attack service
    """
    is_active = attack_executor and attack_executor.is_running
    return {
        "status": "active" if is_active else "idle",
        "timestamp": get_timestamp(),
        "message": "BPI attack service ready",  # 对齐VMScape的消息
        "version": "1.0.0"
    }

@app.post("/attack/start")
async def start_attack(request: Optional[Dict[str, Any]] = Body(default=None)):
    """
    Start BPI attack execution
    
    Args:
        instruction_type: Target instruction type (jump/call/ret or None for all)
        custom_args: Custom command line arguments
        
    Returns:
        Attack start confirmation
    """
    global attack_executor
    
    async with attack_lock:
        # Check if attack already running
        if attack_executor and attack_executor.is_running:
            raise HTTPException(
                status_code=409,
                detail="Attack already in progress"
            )
        
        # Create executor if needed
        if attack_executor is None:
            attack_executor = BPIAttackExecutor(broadcast_message)
        
        request_data = request or {}
        config_data = request_data.get("config", {}) if isinstance(request_data, dict) else {}
        instruction_type = config_data.get("instruction_type") if isinstance(config_data, dict) else None
        custom_args = config_data.get("custom_args") if isinstance(config_data, dict) else None

        # Start attack
        success = await attack_executor.start_attack(instruction_type, custom_args)
        
        if not success:
            print("Failed to start BPI attack process.")
            raise HTTPException(
                status_code=500,
                detail="Failed to start attack process"
            )
        
        return {
            "status": "started",
            "timestamp": get_timestamp(),
            "message": "BPI attack started successfully",
            "instruction_type": instruction_type or "all",
            "processor_arch": config.PROCESSOR_ARCH.value,
        }

@app.post("/attack/stop")
async def stop_attack():
    """
    Stop the running attack
    
    Returns:
        Stop confirmation
    """
    global attack_executor
    
    async with attack_lock:
        if attack_executor:
            await attack_executor.stop_attack()
        
        return {
            "status": "stopped",
            "message": "Attack stopped successfully",
            "timestamp": get_timestamp()
        }

@app.post("/attack/reset")
async def reset_attack():
    """
    Reset attack state for next execution
    
    Returns:
        Reset confirmation
    """
    global attack_executor
    
    async with attack_lock:
        if attack_executor:
            await attack_executor.reset_state()
        
        return {
            "status": "reset",
            "message": "Attack state reset successfully",
            "timestamp": get_timestamp()
        }

@app.get("/attack/results")
async def get_attack_results():
    """
    Get results from the most recent attack
    
    Returns:
        Attack results if available
    """
    if not attack_executor:
        raise HTTPException(status_code=404, detail="No attack data available")
    
    return {
        "status": "success" if attack_executor.instruction_results else "no_results",
        "total_time_seconds": sum(attack_executor.total_times.values()) 
                             if attack_executor.total_times else 0,
        "phase_times": attack_executor.total_times,
        "instruction_results": attack_executor.instruction_results,
        "timestamp": get_timestamp()
    }


@app.get("/attack/status")
async def get_attack_status():
    """
    Compatibility endpoint required by MODULE_INTEGRATION.md:
    Returns current state, recent execution summary, and recent report summary.
    """
    if not attack_executor:
        return {
            "status": "idle",
            "recent_execution_summary": None,
            "recent_report_summary": None,
            "timestamp": get_timestamp()
        }

    state = "running" if attack_executor.is_running else "stopped"
    recent_summary = getattr(attack_executor, "last_execution_summary", None)
    recent_report = getattr(attack_executor, "last_report_summary", None)

    return {
        "status": state,
        "recent_execution_summary": recent_summary,
        "recent_report_summary": recent_report,
        "timestamp": get_timestamp()
    }

@app.get("/metadata")
async def get_metadata():
    """
    Get system metadata of the host machine (对齐VMScape的/metadata接口)
    
    Returns:
        Host system information
    """
    return {
        "os": platform.system() + " " + platform.release(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu": platform.processor(),
        "hostname": platform.node(),
        "timestamp": get_timestamp()
    }

@app.get("/config")
async def get_config():
    """
    Get current service configuration
    
    Returns:
        Service configuration details
    """
    return {
        "api_host": config.API_HOST,
        "api_port": config.API_PORT,
        "processor_arch": config.PROCESSOR_ARCH.value,
        "cpu_core": config.CPU_CORE,
        "taskset_enabled": config.TASKSET_ENABLED,
        "phase_timeout": config.PHASE_TIMEOUT,
        "total_timeout": config.TOTAL_TIMEOUT,
        "experiments_root": config.EXPERIMENTS_ROOT,
        "timestamp": get_timestamp()
    }

@app.get("/health")
async def health_check():
    """Basic health check endpoint"""
    return {"healthy": True, "timestamp": get_timestamp()}

# ============================================================================
# WebSocket Endpoint
# ============================================================================

@app.websocket("/attack")
async def websocket_attack(websocket: WebSocket):
    """
    WebSocket endpoint for real-time attack monitoring and control
    
    Accepted commands:
    - {"action": "start", "config": {...}}: Start attack
    - {"action": "stop"}: Stop attack
    - {"action": "reset"}: Reset state
    
    Server sends:
    - Attack progress events
    - Result data
    - Error messages
    """
    await websocket.accept()
    active_websockets.append(websocket)
    
    try:
        logger.info(f"WebSocket client connected. Active clients: {len(active_websockets)}")
        
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON message",
                    "timestamp": get_timestamp()
                })
                continue
            
            action = msg.get("action")
            
            if action == "start":
                async with attack_lock:
                    global attack_executor
                    
                    if attack_executor and attack_executor.is_running:
                        await websocket.send_json({
                            "type": "error",
                            "message": "Attack already in progress",
                            "timestamp": get_timestamp()
                        })
                        continue
                    
                    if attack_executor is None:
                        attack_executor = BPIAttackExecutor(broadcast_message)
                    
                    config_data = msg.get("config", {})
                    instruction_type = config_data.get("instruction_type")
                    custom_args = config_data.get("custom_args")
                    
                    success = await attack_executor.start_attack(
                        instruction_type=instruction_type,
                        custom_args=custom_args
                    )
                    
                    if not success:
                        await websocket.send_json({
                            "type": "error",
                            "message": "Failed to start attack",
                            "timestamp": get_timestamp()
                        })
            
            elif action == "stop":
                async with attack_lock:
                    if attack_executor:
                        await attack_executor.stop_attack()
            
            elif action == "reset":
                async with attack_lock:
                    if attack_executor:
                        await attack_executor.reset_state()
            
            else:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Unknown action: {action}",
                    "timestamp": get_timestamp()
                })
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket client disconnected. Remaining: {len(active_websockets) - 1}")
        if websocket in active_websockets:
            active_websockets.remove(websocket)
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_websockets:
            active_websockets.remove(websocket)

# ============================================================================
# Startup and Shutdown Events
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Initialize service on startup (对齐VMScape的启动逻辑)"""
    logger.info("BPI Attack Service starting...")
    logger.info(f"Configuration: {config.PROCESSOR_ARCH.value} @ CPU core {config.CPU_CORE}")
    logger.info(f"Service will listen on {config.API_HOST}:{config.API_PORT}")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown (对齐VMScape的清理逻辑)"""
    global attack_executor
    logger.info("BPI Attack Service shutting down...")
    
    # Stop any running attack
    if attack_executor:
        await attack_executor.stop_attack()

# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    import getpass
    import subprocess
    import time
    import os
    
    print("--------------------------------------------------")
    print("BPI Attack Backend Server")
    
    # Check if port is occupied and kill it (对齐VMScape的端口检查逻辑)
    try:
        result = subprocess.run(["lsof", "-t", f"-i:{config.API_PORT}"], capture_output=True, text=True)
        pids = result.stdout.strip().split()
        for pid in pids:
            if pid and int(pid) != os.getpid():
                print(f"[Init] Port {config.API_PORT} is occupied by PID {pid}. Restarting port (Killing old process)...")
                try:
                    os.kill(int(pid), 9)
                except:
                    pass
        if pids:
            time.sleep(1)
    except Exception:
        pass

    print("BPI attack execution requires sudo permissions.")
    pwd = getpass.getpass("Please enter sudo password (it will only be kept in memory for this session): ")
    os.environ["BPI_SUDO_PWD"] = pwd
    
    # Initial cleanup (对齐VMScape的清理逻辑)
    print("[Init] Cleaning up any leftover processes...")
    try:
        child = pexpect.spawn("sudo pkill -9 -f 'bpi_attack'", encoding="utf-8")
        idx = child.expect([r"\[sudo\].*?:", r"密码", r"password", pexpect.EOF, pexpect.TIMEOUT], timeout=3)
        if idx in (0, 1, 2):
            child.sendline(pwd)
            child.expect(pexpect.EOF)
    except Exception:
        pass

    print("Password stored & Environment cleaned. Starting server on http://0.0.0.0:3031")
    print("--------------------------------------------------")
    uvicorn.run(
        app,
        host=config.API_HOST,
        port=config.API_PORT,
        log_level=config.LOG_LEVEL,
    )