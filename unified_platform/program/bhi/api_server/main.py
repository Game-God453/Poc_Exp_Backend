import asyncio
import os
import platform
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect

app = FastAPI(title="bhi")
MODULE_NAME = "bhi"
MODULE_ROOT = Path(__file__).resolve().parents[1]
POC_ROOT = MODULE_ROOT / "poc"
POC_RUN_SCRIPT = POC_ROOT / "run.sh"
DEFAULT_TARGET = os.getenv("BHI_TARGET", "INTEL_10_GEN")

connected_clients: set[WebSocket] = set()
attack_task: asyncio.Task | None = None
attack_process: asyncio.subprocess.Process | None = None
state: dict[str, Any] = {
    "status": "idle",
    "summary": "服务已就绪",
    "report": None,
    "recent_execution_summary": None,
    "recent_report_summary": None,
    "mode": None,
    "last_error": None,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_wsl() -> bool:
    return bool(os.getenv("WSL_DISTRO_NAME")) or "microsoft" in platform.release().lower()


def wsl_path_from_windows_path(path: Path) -> str:
    resolved = path.resolve()
    drive = resolved.drive.rstrip(":\\/ ").lower()
    remainder = str(resolved)[len(resolved.drive):].replace("\\", "/")
    if remainder.startswith("/"):
        remainder = remainder[1:]
    return f"/mnt/{drive}/{remainder}"


def build_command(mode: str, target: str) -> tuple[list[str], str]:
    if os.name == "nt" and shutil.which("wsl.exe"):
        poc_root = wsl_path_from_windows_path(POC_ROOT)
        command = f"cd {shlex.quote(poc_root)} && ALLOW_WSL=1 TARGET={shlex.quote(target)} ./run.sh {shlex.quote(mode)}"
        return ["wsl.exe", "bash", "-lc", command], poc_root
    return ["bash", str(POC_RUN_SCRIPT), mode], str(POC_ROOT)


async def broadcast(payload: dict[str, Any]) -> None:
    dead_clients: list[WebSocket] = []
    for ws in list(connected_clients):
        try:
            await ws.send_json(payload)
        except Exception:
            dead_clients.append(ws)
    for ws in dead_clients:
        connected_clients.discard(ws)


async def stream_process_output(process: asyncio.subprocess.Process) -> list[str]:
    lines: list[str] = []
    assert process.stdout is not None
    assert process.stderr is not None

    async def read_stream(stream: asyncio.StreamReader, stream_name: str) -> None:
        while True:
            raw_line = await stream.readline()
            if not raw_line:
                break
            line = raw_line.decode(errors="replace").rstrip()
            if not line:
                continue
            lines.append(line)
            if stream_name == "stderr":
                print(f"[attack][stderr] {line}", file=sys.stderr, flush=True)
            else:
                print(f"[attack][stdout] {line}", flush=True)
            await broadcast({
                "type": "log",
                "stream": stream_name,
                "message": line,
                "timestamp": now_iso(),
            })

    await asyncio.gather(read_stream(process.stdout, "stdout"), read_stream(process.stderr, "stderr"))
    return lines


async def run_attack(mode: str, target: str) -> None:
    global state, attack_process

    state["status"] = "running"
    state["summary"] = f"启动 {mode} 中"
    state["mode"] = mode
    await broadcast({
        "type": "phase_progress",
        "phase_index": 1,
        "phase_name": "environment_build",
        "progress": {"percent": 10},
        "display": "环境依赖构建中",
        "render": "progress_bar",
        "timestamp": now_iso(),
    })
    command, workdir = build_command(mode, target)
    await broadcast({
        "type": "phase_progress",
        "phase_index": 2,
        "phase_name": "analysis",
        "progress": {"percent": 35},
        "display": f"正在执行 {mode} PoC",
        "render": "animation",
        "timestamp": now_iso(),
    })

    try:
        attack_process = await asyncio.create_subprocess_exec(
            *command,
            cwd=workdir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        state["status"] = "error"
        state["summary"] = f"启动失败: {exc}"
        state["last_error"] = str(exc)
        await broadcast({
            "type": "report_file",
            "phase_index": 4,
            "phase_name": "report_generation",
            "report_file": {
                "name": "report.md",
                "format": "markdown",
                "content": f"# BHI 报告\n\n启动失败：{exc}",
            },
            "display": "报告已生成",
            "render": "markdown",
            "timestamp": now_iso(),
        })
        await broadcast({
            "type": "attack_complete",
            "success": False,
            "report": {
                "module": MODULE_NAME,
                "summary": f"启动失败: {exc}",
                "findings": [],
                "artifacts": [],
            },
            "timestamp": now_iso(),
        })
        return

    lines = await stream_process_output(attack_process)
    exit_code = await attack_process.wait()
    attack_process = None

    success = exit_code == 0
    summary = f"{mode} 结束，退出码 {exit_code}"
    report_text = "\n".join([
        "# BHI 报告",
        "",
        f"- 模式: {mode}",
        f"- 目标: {target}",
        f"- 退出码: {exit_code}",
        "",
        "## 输出摘要",
        "",
        "```text",
        *lines[-80:],
        "```",
    ])

    state["status"] = "idle" if success else "error"
    state["summary"] = summary
    state["last_error"] = None if success else f"exit_code={exit_code}"
    state["report"] = {
        "module": MODULE_NAME,
        "summary": summary,
        "findings": [],
        "artifacts": [],
    }
    state["recent_execution_summary"] = {
        "mode": mode,
        "target": target,
        "exit_code": exit_code,
    }
    state["recent_report_summary"] = {
        "success": success,
        "exit_code": exit_code,
        "line_count": len(lines),
    }

    await broadcast({
        "type": "phase_progress",
        "phase_index": 3,
        "phase_name": "execution",
        "progress": {"percent": 85},
        "display": "PoC 执行完成",
        "render": "progress_bar",
        "timestamp": now_iso(),
    })
    await broadcast({
        "type": "report_file",
        "phase_index": 4,
        "phase_name": "report_generation",
        "report_file": {
            "name": "report.md",
            "format": "markdown",
            "content": report_text,
        },
        "display": "报告已生成",
        "render": "markdown",
        "timestamp": now_iso(),
    })
    await broadcast({
        "type": "attack_complete",
        "success": success,
        "report": state["report"],
        "timestamp": now_iso(),
    })


@app.post("/attack/start")
async def start_attack(request: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
    global attack_task
    if attack_task and not attack_task.done():
        return {"status": "running", "module": MODULE_NAME}
    request_data = request or {}
    config_data = request_data.get("config", {}) if isinstance(request_data, dict) else {}
    mode = str(config_data.get("mode") or request_data.get("mode") or "inter_mode")
    target = str(config_data.get("target") or request_data.get("target") or DEFAULT_TARGET)
    state["status"] = "running"
    state["summary"] = f"启动 {mode} 中"
    state["mode"] = mode
    attack_task = asyncio.create_task(run_attack(mode, target))
    return {"status": "ok", "module": MODULE_NAME, "mode": mode, "target": target}


@app.post("/attack/stop")
async def stop_attack() -> dict[str, Any]:
    global attack_task, attack_process
    if attack_task and not attack_task.done():
        attack_task.cancel()
    if attack_process and attack_process.returncode is None:
        attack_process.terminate()
    attack_process = None
    state["status"] = "stopped"
    state["summary"] = "已停止"
    state["last_error"] = None
    return {"status": "ok", "module": MODULE_NAME}


@app.post("/attack/reset")
async def reset_attack() -> dict[str, Any]:
    global attack_task, attack_process
    if attack_task and not attack_task.done():
        attack_task.cancel()
    if attack_process and attack_process.returncode is None:
        attack_process.terminate()
    attack_task = None
    attack_process = None
    state.update({
        "status": "idle",
        "summary": "服务已就绪",
        "report": None,
        "recent_execution_summary": None,
        "recent_report_summary": None,
        "mode": None,
        "last_error": None,
    })
    return {"status": "ok", "module": MODULE_NAME}


@app.get("/attack/status")
async def attack_status() -> dict[str, Any]:
    return {
        "status": state["status"],
        "summary": state["summary"],
        "report": state["report"],
        "recent_execution_summary": state["recent_execution_summary"],
        "recent_report_summary": state["recent_report_summary"],
        "mode": state["mode"],
        "last_error": state["last_error"],
        "message": state["summary"],
    }


@app.websocket("/attack")
async def attack_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    connected_clients.add(websocket)
    try:
        while True:
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        connected_clients.discard(websocket)
