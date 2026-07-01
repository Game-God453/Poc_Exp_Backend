import asyncio
import os
import platform
import shlex
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect

app = FastAPI(title="inspectre")
MODULE_NAME = "inspectre"
MODULE_ROOT = Path(__file__).resolve().parents[1]
POC_SRC_DIR = MODULE_ROOT / "poc" / "experiments" / "native-bhi" / "src"
RUN_SCRIPT = POC_SRC_DIR / "run.sh"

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
    drive = resolved.drive.rstrip(":\\/").lower()
    remainder = str(resolved)[len(resolved.drive):].replace("\\", "/")
    if remainder.startswith("/"):
        remainder = remainder[1:]
    return f"/mnt/{drive}/{remainder}"


async def broadcast(payload: dict[str, Any]) -> None:
    dead_clients: list[WebSocket] = []
    for ws in list(connected_clients):
        try:
            await ws.send_json(payload)
        except Exception:
            dead_clients.append(ws)
    for ws in dead_clients:
        connected_clients.discard(ws)


def prepare_run_script() -> None:
    try:
        subprocess.run(
            ["sed", "-i", "s/\r$//", str(RUN_SCRIPT)],
            cwd=str(POC_SRC_DIR),
            check=False,
        )
    except FileNotFoundError:
        pass
    try:
        current_mode = RUN_SCRIPT.stat().st_mode
        RUN_SCRIPT.chmod(current_mode | 0o111)
    except OSError:
        pass


def build_command(mode: str, secret: str | None, extra_args: list[str]) -> tuple[list[str], str]:
    if mode == "probe":
        args = ["-p"]
    elif mode == "test_rate":
        args = ["test_rate"]
    elif mode == "leak_shadow":
        args = ["leak_shadow", "-s", secret or "!"]
    else:
        args = [mode]
    args.extend(extra_args)

    if os.name == "nt" and shutil.which("wsl.exe"):
        poc_root = wsl_path_from_windows_path(POC_SRC_DIR)
        quoted_args = " ".join(shlex.quote(arg) for arg in args)
        command = (
            f"cd {shlex.quote(poc_root)} && "
            f"sudo -S ./run.sh {quoted_args}"
        )
        return ["wsl.exe", "bash", "-lc", command], poc_root

    if os.name == "nt":
        raise RuntimeError("Inspectre requires WSL or native Linux. Windows without WSL is not supported.")

    if hasattr(os, "geteuid") and os.geteuid() != 0:
        return ["sudo", "-S", str(RUN_SCRIPT), *args], str(POC_SRC_DIR)
    return [str(RUN_SCRIPT), *args], str(POC_SRC_DIR)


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


async def run_attack(mode: str, secret: str | None, extra_args: list[str]) -> None:
    global state, attack_process

    state["status"] = "running"
    state["summary"] = f"启动 {mode} 中"
    state["mode"] = mode

    await broadcast({
        "type": "phase_progress",
        "phase_index": 1,
        "phase_name": "environment_build",
        "progress": {"percent": 10},
        "display": "环境依赖检查中",
        "render": "progress_bar",
        "timestamp": now_iso(),
    })

    prepare_run_script()
    command, workdir = build_command(mode, secret, extra_args)

    await broadcast({
        "type": "phase_progress",
        "phase_index": 2,
        "phase_name": "analysis",
        "progress": {"percent": 40},
        "display": f"正在执行 {mode}",
        "render": "animation",
        "timestamp": now_iso(),
    })

    try:
        attack_process = await asyncio.create_subprocess_exec(
            *command,
            cwd=workdir,
            stdin=sys.stdin,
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
                "name": "inspectre_report.md",
                "format": "markdown",
                "content": f"# Inspectre 报告\n\n启动失败：{exc}",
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
        "# Inspectre 报告",
        "",
        f"- 模式: {mode}",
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
        "secret": secret,
        "args": extra_args,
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
        "phase_name": "report_generation",
        "progress": {"percent": 90},
        "display": "正在生成报告",
        "render": "progress_bar",
        "timestamp": now_iso(),
    })
    await broadcast({
        "type": "report_file",
        "phase_index": 4,
        "phase_name": "report_generation",
        "report_file": {
            "name": "inspectre_report.md",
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
    mode = str(config_data.get("mode") or request_data.get("mode") or "probe")
    secret = config_data.get("secret") or request_data.get("secret")
    extra_args = list(config_data.get("args") or request_data.get("args") or [])

    if is_wsl() and os.getenv("ALLOW_WSL", "0") != "1":
        raise HTTPException(status_code=400, detail="WSL detected. Set ALLOW_WSL=1 if you really want to run this PoC in WSL.")

    state["status"] = "running"
    state["summary"] = f"启动 {mode} 中"
    state["mode"] = mode
    attack_task = asyncio.create_task(run_attack(mode, secret, extra_args))
    return {"status": "ok", "module": MODULE_NAME, "mode": mode}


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
