"""
GhostRace Attack Service Backend
Provides HTTP and WebSocket APIs for coordinating GhostRace exploit execution and real-time monitoring
"""

import asyncio
import json
import logging
import datetime
import platform
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pexpect

from config import config
from ghostrace_attack import GhostRaceAttackExecutor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="GhostRace Attack Service API",
    version="1.0.0",
    description="HTTP + WebSocket API for GhostRace (CVE-2024-2193) exploit execution"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

attack_executor: GhostRaceAttackExecutor = None
active_websockets: List[WebSocket] = []
attack_lock = asyncio.Lock()

def get_timestamp() -> str:
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def get_attack_status_value() -> str:
    if not attack_executor:
        return "idle"
    if attack_executor.is_running:
        return "running"
    if getattr(attack_executor, "last_error", None):
        return "error"
    return "stopped"

async def broadcast_message(msg: Dict[str, Any]):
    disconnected = []
    for ws in active_websockets.copy():
        try:
            await ws.send_json(msg)
        except Exception as e:
            logger.error(f"Failed to send message to WebSocket: {e}")
            disconnected.append(ws)
    for ws in disconnected:
        if ws in active_websockets:
            active_websockets.remove(ws)


@app.get("/status")
async def get_status():
    return {
        "status": get_attack_status_value(),
        "timestamp": get_timestamp(),
        "message": "GhostRace attack service ready",
        "version": "1.0.0"
    }


@app.get("/attack/status")
async def get_attack_status():
    return {
        "status": get_attack_status_value(),
        "recent_execution_summary": getattr(attack_executor, "last_execution_summary", None) if attack_executor else None,
        "recent_report_summary": getattr(attack_executor, "last_report_summary", None) if attack_executor else None,
        "timestamp": get_timestamp(),
    }


@app.post("/attack/start")
async def start_attack(request: Optional[Dict[str, Any]] = Body(default=None)):
    global attack_executor
    async with attack_lock:
        if attack_executor and attack_executor.is_running:
            raise HTTPException(status_code=409, detail="Attack already in progress")
        if attack_executor is None:
            attack_executor = GhostRaceAttackExecutor(broadcast_message)
        request_data = request or {}
        config_data = request_data.get("config", {}) if isinstance(request_data, dict) else {}
        custom_args = config_data.get("custom_args") if isinstance(config_data, dict) else None
        success = await attack_executor.start_attack(custom_args)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to start attack process")
        # Include the actual command started for client-side visibility
        return {
            "status": "started",
            "timestamp": get_timestamp(),
            "message": "GhostRace attack started successfully",
            "command": attack_executor.last_command,
            "result": attack_executor.results if attack_executor.results else {},
            "processor_arch": config.PROCESSOR_ARCH.value,
        }


@app.post("/attack/stop")
async def stop_attack():
    global attack_executor
    async with attack_lock:
        if attack_executor:
            await attack_executor.stop_attack()
        return {"status": "stopped", "message": "Attack stopped successfully", "timestamp": get_timestamp()}


@app.post("/attack/reset")
async def reset_attack():
    global attack_executor
    async with attack_lock:
        if attack_executor:
            await attack_executor.reset_state()
        return {"status": "reset", "message": "Attack state reset successfully", "timestamp": get_timestamp()}


@app.get("/attack/results")
async def get_attack_results():
    if not attack_executor:
        raise HTTPException(status_code=404, detail="No attack data available")
    return {
        "status": "success" if attack_executor.results else "no_results",
        "total_time_seconds": sum(attack_executor.total_times.values()) if attack_executor.total_times else 0,
        "phase_times": attack_executor.total_times,
        "results": attack_executor.results,
        "timestamp": get_timestamp()
    }


@app.get("/metadata")
async def get_metadata():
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
    return {"healthy": True, "timestamp": get_timestamp()}


@app.websocket("/attack")
async def websocket_attack(websocket: WebSocket):
    await websocket.accept()
    active_websockets.append(websocket)
    try:
        logger.info(f"WebSocket client connected. Active clients: {len(active_websockets)}")
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON message", "timestamp": get_timestamp()})
                continue
            action = msg.get("action")
            if action == "start":
                async with attack_lock:
                    global attack_executor
                    if attack_executor and attack_executor.is_running:
                        await websocket.send_json({"type": "error", "message": "Attack already in progress", "timestamp": get_timestamp()})
                        continue
                    if attack_executor is None:
                        attack_executor = GhostRaceAttackExecutor(broadcast_message)
                    config_data = msg.get("config", {})
                    custom_args = config_data.get("custom_args")
                    success = await attack_executor.start_attack(custom_args)
                    if not success:
                        await websocket.send_json({"type": "error", "message": "Failed to start attack", "timestamp": get_timestamp()})
            elif action == "stop":
                async with attack_lock:
                    if attack_executor:
                        await attack_executor.stop_attack()
            elif action == "reset":
                async with attack_lock:
                    if attack_executor:
                        await attack_executor.reset_state()
            else:
                await websocket.send_json({"type": "error", "message": f"Unknown action: {action}", "timestamp": get_timestamp()})
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
        if websocket in active_websockets:
            active_websockets.remove(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in active_websockets:
            active_websockets.remove(websocket)


@app.on_event("startup")
async def startup_event():
    logger.info("GhostRace Attack Service starting...")
    logger.info(f"Configuration: {config.PROCESSOR_ARCH.value} @ CPU core {config.CPU_CORE}")
    logger.info(f"Service will listen on {config.API_HOST}:{config.API_PORT}")


@app.on_event("shutdown")
async def shutdown_event():
    global attack_executor
    logger.info("GhostRace Attack Service shutting down...")
    if attack_executor:
        await attack_executor.stop_attack()


if __name__ == "__main__":
    import uvicorn
    import getpass
    import subprocess
    import time
    import os

    print("GhostRace attack backend server")
    try:
        result = subprocess.run(["lsof", "-t", f"-i:{config.API_PORT}"], capture_output=True, text=True)
        pids = result.stdout.strip().split()
        for pid in pids:
            if pid and int(pid) != os.getpid():
                try:
                    os.kill(int(pid), 9)
                except Exception:
                    pass
        if pids:
            time.sleep(1)
    except Exception:
        pass

    pwd = getpass.getpass("Please enter sudo password (it will only be kept in memory for this session): ")
    os.environ["GHOSTRACE_SUDO_PWD"] = pwd

    print("[Init] Cleaning up any leftover processes...")
    try:
        child = pexpect.spawn("sudo pkill -9 -f 'ghostrace'", encoding="utf-8")
        idx = child.expect([r"\[sudo\].*?:", r"密码", r"password", pexpect.EOF, pexpect.TIMEOUT], timeout=3)
        if idx in (0, 1, 2):
            child.sendline(pwd)
            child.expect(pexpect.EOF)
    except Exception:
        pass

    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT)
