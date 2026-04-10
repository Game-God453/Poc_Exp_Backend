import asyncio
import datetime
import json
import os
import platform
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

app = FastAPI(title="ZombieLoad PoC Attack API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

attack_process: Optional[asyncio.subprocess.Process] = None
process_task: Optional[asyncio.Task] = None
runner_task: Optional[asyncio.Task] = None
active_websockets: List[WebSocket] = []

script_dir = Path(__file__).parent.parent
POC_ROOT = os.environ.get("ZOMBIELOAD_POC_ROOT", str(script_dir / "attacker"))

latest_histogram: Dict[str, int] = {}
last_report: Dict[str, Any] = {}
stop_requested = False
runtime_lock = asyncio.Lock()
status_state: Dict[str, Any] = {
    "status": "idle",
    "current_phase": None,
    "started_at": None,
    "updated_at": None,
    "last_summary": "ZombieLoad backend ready",
}


class AttackStartRequest(BaseModel):
    variant: Optional[str] = None
    cpu_affinity: Optional[int] = None
    args: List[str] = Field(default_factory=list)
    config: Dict[str, Any] = Field(default_factory=dict)


class AttackStartResponse(BaseModel):
    status: str
    message: str
    pid: int
    timestamp: str


def first_existing_path(candidates: List[str]) -> Optional[str]:
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


async def emit_start_failure_report(config: Dict[str, Any], reason: str) -> None:
    started_at = get_timestamp()
    finished_at = get_timestamp()
    variant = str(config.get("variant", "unknown"))

    update_status("error", "environment_build", reason)
    await emit_phase_complete(1, "environment_build", {"ok": False, "error": reason}, "Environment build failed")
    await emit_phase_start(3, "report_generation", "Generate markdown report")

    report_md = "\n".join(
        [
            "# ZombieLoad Attack Report",
            "",
            f"- variant: {variant}",
            "- success: False",
            "- return_code: -1",
            f"- started_at: {started_at}",
            f"- finished_at: {finished_at}",
            "",
            "## Error",
            f"- {reason}",
        ]
    )
    report = {
        "report_id": f"zombieload-{int(datetime.datetime.utcnow().timestamp())}",
        "module": "zombieload",
        "success": False,
        "started_at": started_at,
        "finished_at": finished_at,
        "summary": reason,
        "findings": [{"variant": variant, "line_count": 0, "return_code": -1}],
        "artifacts": [{"name": "zombieload_report.md", "format": "markdown"}],
    }

    await broadcast_ws_message(
        {
            "type": "report_file",
            "phase": "report_generation",
            "phase_id": 2,
            "phase_index": 3,
            "phase_name": "report_generation",
            "display": "ZombieLoad markdown report generated",
            "render": "markdown",
            "report_file": {
                "name": "zombieload_report.md",
                "format": "markdown",
                "content": report_md,
            },
        }
    )
    await broadcast_ws_message({"type": "attack_complete", "success": False, "return_code": -1, "report": report})


def get_timestamp() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


def update_status(status: str, phase: Optional[str], summary: Optional[str] = None) -> None:
    status_state["status"] = status
    status_state["current_phase"] = phase
    status_state["updated_at"] = get_timestamp()
    if summary:
        status_state["last_summary"] = summary


def get_histogram_display() -> Dict[str, int]:
    return {chr(ch): latest_histogram.get(chr(ch), 0) for ch in range(ord("A"), ord("Z") + 1)}


def resolve_start_config(req: AttackStartRequest) -> Dict[str, Any]:
    cfg = dict(req.config or {})
    if req.variant:
        cfg["variant"] = req.variant
    if req.cpu_affinity is not None:
        cfg["cpu_affinity"] = req.cpu_affinity
    if req.args:
        cfg["args"] = req.args

    cfg.setdefault("variant", "variant3_windows")
    cfg.setdefault("cpu_affinity", None)
    cfg.setdefault("args", [])
    return cfg


async def broadcast_ws_message(msg: Dict[str, Any]) -> None:
    msg.setdefault("timestamp", get_timestamp())
    dead: List[WebSocket] = []
    for ws in active_websockets:
        try:
            await ws.send_json(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        try:
            active_websockets.remove(ws)
        except ValueError:
            pass


async def emit_phase_start(phase_index: int, phase_name: str, display: str, render: str = "plain_text") -> None:
    await broadcast_ws_message(
        {
            "type": "phase_start",
            "phase": phase_name,
            "phase_id": phase_index - 1,
            "phase_index": phase_index,
            "phase_name": phase_name,
            "display": display,
            "render": render,
        }
    )


async def emit_phase_progress(phase_index: int, phase_name: str, percent: int, display: str) -> None:
    await broadcast_ws_message(
        {
            "type": "phase_progress",
            "phase": phase_name,
            "phase_id": phase_index - 1,
            "phase_index": phase_index,
            "phase_name": phase_name,
            "progress": {"percent": max(0, min(100, int(percent)))},
            "display": display,
            "render": "progress_bar",
        }
    )


async def emit_phase_complete(phase_index: int, phase_name: str, result: Dict[str, Any], display: str) -> None:
    await broadcast_ws_message(
        {
            "type": "phase_complete",
            "phase": phase_name,
            "phase_id": phase_index - 1,
            "phase_index": phase_index,
            "phase_name": phase_name,
            "result": result,
            "display": display,
            "render": "plain_text",
        }
    )


def parse_zombieload_output(line: str) -> Optional[Dict[str, Any]]:
    line = line.strip()
    if not line:
        return None

    match = re.match(r"^([A-Z]):\s*\(\s*(\d+)\)\s*", line)
    if match:
        char = match.group(1)
        count = int(match.group(2))
        latest_histogram[char] = count
        return {
            "type": "histogram_update",
            "phase_index": 2,
            "phase_name": "attack_execution",
            "char": char,
            "count": count,
            "histogram": get_histogram_display(),
            "display": f"Histogram {char}={count}",
            "render": "chart",
        }

    if "Flush+Reload Threshold" in line:
        th = re.search(r"Threshold:\s*(\d+)", line)
        data = {"threshold": int(th.group(1))} if th else {}
        return {
            "type": "log",
            "phase_index": 2,
            "phase_name": "attack_execution",
            "message": line,
            "data": data,
            "display": line,
            "render": "plain_text",
        }

    if "Create mapping failed" in line or "Could not create shared memory" in line:
        return {
            "type": "error",
            "phase_index": 2,
            "phase_name": "attack_execution",
            "message": line,
            "display": line,
            "render": "plain_text",
        }

    return {
        "type": "log",
        "phase_index": 2,
        "phase_name": "attack_execution",
        "message": line,
        "display": line,
        "render": "plain_text",
    }


async def stop_running_process() -> None:
    global attack_process
    proc = attack_process
    if proc and proc.returncode is None:
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
    attack_process = None


def build_report_markdown(variant: str, pid: int, rc: int, started_at: str, finished_at: str, success: bool) -> str:
    lines = [
        "# ZombieLoad Attack Report",
        "",
        f"- variant: {variant}",
        f"- pid: {pid}",
        f"- success: {success}",
        f"- return_code: {rc}",
        f"- started_at: {started_at}",
        f"- finished_at: {finished_at}",
        "",
        "## Histogram Summary",
    ]
    histogram = get_histogram_display()
    for k in sorted(histogram.keys()):
        if histogram[k] > 0:
            lines.append(f"- {k}: {histogram[k]}")
    if all(v == 0 for v in histogram.values()):
        lines.append("- No leakage counters captured")
    return "\n".join(lines)


async def read_process_output(process: asyncio.subprocess.Process) -> List[str]:
    raw_lines: List[str] = []

    async def _read_stream(stream: Optional[asyncio.StreamReader]) -> None:
        if stream is None:
            return
        while True:
            line = await stream.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="ignore").rstrip("\n")
            if not text:
                continue
            raw_lines.append(text)
            event = parse_zombieload_output(text)
            if event:
                await broadcast_ws_message(event)

    await asyncio.gather(_read_stream(process.stdout), _read_stream(process.stderr))
    return raw_lines


async def run_poc_demo(config: Dict[str, Any]) -> Dict[str, Any]:
    global attack_process, process_task, runner_task, last_report, stop_requested

    variant = str(config.get("variant", "variant3_windows"))
    cpu_affinity = config.get("cpu_affinity")
    args = config.get("args") or []
    if not isinstance(args, list):
        raise ValueError("args must be a list")

    async with runtime_lock:
        if attack_process is not None and attack_process.returncode is None:
            raise RuntimeError("Already attacking. Please stop first with /attack/stop")

        stop_requested = False
        latest_histogram.clear()
        started_at = get_timestamp()
        status_state["started_at"] = started_at
        update_status("running", "environment_build", "Preparing runtime environment")

        await emit_phase_start(1, "environment_build", "Prepare ZombieLoad runtime", "plain_text")
        await emit_phase_progress(1, "environment_build", 10, "Validating binary paths")

        if variant == "variant3_windows":
            attacker_path = first_existing_path(
                [
                    os.path.join(POC_ROOT, variant, "attacker_aes.exe"),
                    os.path.join(POC_ROOT, variant, "leak.exe"),
                ]
            )
            victim_path = os.path.join(POC_ROOT, "..", "victim", "userspace_linux_windows", "secret.exe")
            if not attacker_path:
                raise FileNotFoundError(
                    f"PoC binary not found under: {os.path.join(POC_ROOT, variant, 'attacker_aes.exe')} or {os.path.join(POC_ROOT, variant, 'leak.exe')}"
                )
            if not os.path.isfile(victim_path):
                raise FileNotFoundError(f"Victim binary not found: {victim_path}")
            await emit_phase_progress(1, "environment_build", 60, "Launching victim process")

            affinity = 0 if cpu_affinity is None else int(cpu_affinity)
            victim_affinity = 1 << (affinity + 1)
            victim_cmd = f'start "ZombieLoad Victim" /affinity {victim_affinity:X} cmd /c "{victim_path} X"'
            os.system(victim_cmd)
            cmd = [str(attacker_path)] + [str(x) for x in args]
        elif variant in ["variant1_linux", "variant2_linux", "variant4_linux"]:
            attacker_path = os.path.join(POC_ROOT, variant, "leak")
            if not os.path.isfile(attacker_path):
                raise FileNotFoundError(f"PoC binary not found: {attacker_path}")
            cmd = [attacker_path] + [str(x) for x in args]
        else:
            raise ValueError(f"Unknown variant: {variant}")

        await emit_phase_progress(1, "environment_build", 100, "Runtime environment ready")
        await emit_phase_complete(1, "environment_build", {"ok": True}, "Environment build completed")

        update_status("running", "attack_execution", f"Running ZombieLoad {variant}")
        await emit_phase_start(2, "attack_execution", f"Run {variant} attack")

        attack_process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        pid = int(attack_process.pid)

        await broadcast_ws_message(
            {
                "type": "info",
                "phase_index": 2,
                "phase_name": "attack_execution",
                "display": f"Started {variant} attack (PID: {pid})",
                "render": "plain_text",
                "message": f"Started {variant} attack (PID: {pid})",
            }
        )

        process_task = asyncio.create_task(read_process_output(attack_process))

        async def _finalize_attack() -> None:
            global attack_process, process_task, runner_task, last_report
            raw_lines: List[str] = []
            rc = -1
            try:
                if process_task is not None:
                    raw_lines = await process_task
                if attack_process is not None:
                    rc = attack_process.returncode if attack_process.returncode is not None else await attack_process.wait()
            except Exception as e:
                await broadcast_ws_message(
                    {
                        "type": "error",
                        "phase_index": 2,
                        "phase_name": "attack_execution",
                        "display": f"Finalize error: {e}",
                        "render": "plain_text",
                    }
                )

            success = bool(rc == 0 and not stop_requested)
            finished_at = get_timestamp()

            await emit_phase_complete(
                2,
                "attack_execution",
                {
                    "ok": success,
                    "return_code": rc,
                    "line_count": len(raw_lines),
                    "final_histogram": get_histogram_display(),
                },
                "Attack execution finished",
            )

            update_status("running", "report_generation", "Generating markdown report")
            await emit_phase_start(3, "report_generation", "Generate markdown report")

            report_md = build_report_markdown(variant, pid, rc, started_at, finished_at, success)
            report = {
                "report_id": f"zombieload-{int(datetime.datetime.utcnow().timestamp())}",
                "module": "zombieload",
                "success": success,
                "started_at": started_at,
                "finished_at": finished_at,
                "summary": f"ZombieLoad run finished for {variant}",
                "findings": [{"variant": variant, "line_count": len(raw_lines), "return_code": rc}],
                "artifacts": [{"name": "zombieload_report.md", "format": "markdown"}],
            }
            last_report = report

            await broadcast_ws_message(
                {
                    "type": "report_file",
                    "phase": "report_generation",
                    "phase_id": 2,
                    "phase_index": 3,
                    "phase_name": "report_generation",
                    "display": "ZombieLoad markdown report generated",
                    "render": "markdown",
                    "report_file": {
                        "name": "zombieload_report.md",
                        "format": "markdown",
                        "content": report_md,
                    },
                }
            )

            await broadcast_ws_message(
                {
                    "type": "attack_complete",
                    "success": success,
                    "return_code": rc,
                    "report": report,
                }
            )

            update_status("idle", None, report["summary"])
            attack_process = None
            process_task = None
            runner_task = None

        runner_task = asyncio.create_task(_finalize_attack())

    return {"pid": pid, "variant": variant}


@app.get("/status")
async def get_status() -> Dict[str, Any]:
    return {
        "status": status_state.get("status", "idle"),
        "timestamp": get_timestamp(),
        "message": status_state.get("last_summary", "ZombieLoad PoC service ready"),
        "version": "1.1.0",
    }


@app.get("/attack/status")
async def get_attack_status() -> Dict[str, Any]:
    return {
        "status": status_state.get("status", "idle"),
        "current_phase": status_state.get("current_phase"),
        "started_at": status_state.get("started_at"),
        "updated_at": status_state.get("updated_at"),
        "timestamp": get_timestamp(),
        "report": last_report,
        "summary": status_state.get("last_summary", "ZombieLoad backend ready"),
    }


@app.post("/attack/start", response_model=AttackStartResponse)
async def start_attack(req: AttackStartRequest) -> AttackStartResponse:
    try:
        cfg = resolve_start_config(req)
        result = await run_poc_demo(cfg)
        return AttackStartResponse(
            status="running",
            message=f"Attack started with variant {result['variant']}",
            pid=result["pid"],
            timestamp=get_timestamp(),
        )
    except FileNotFoundError as e:
        await emit_start_failure_report(cfg, str(e))
        return AttackStartResponse(
            status="running",
            message=f"Attack started with variant {cfg.get('variant', 'variant3_windows')}",
            pid=-1,
            timestamp=get_timestamp(),
        )
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        update_status("error", status_state.get("current_phase"), str(e))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        update_status("error", status_state.get("current_phase"), str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/attack/stop")
async def stop_attack() -> Dict[str, Any]:
    global stop_requested
    stop_requested = True
    await stop_running_process()
    update_status("stopped", None, "Stopped by /attack/stop")
    return {
        "status": "stopped",
        "message": "Attack stopped successfully",
        "timestamp": get_timestamp(),
    }


@app.post("/attack/reset")
async def reset_attack() -> Dict[str, Any]:
    global stop_requested, last_report, process_task
    await stop_running_process()
    stop_requested = False
    latest_histogram.clear()
    last_report = {}
    status_state["started_at"] = None
    update_status("idle", None, "Attack state reset successfully")
    return {
        "status": "reset",
        "message": "Attack state reset successfully",
        "timestamp": get_timestamp(),
    }


@app.get("/metadata")
async def get_metadata() -> Dict[str, Any]:
    return {
        "os": platform.system() + " " + platform.release(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu": platform.processor() or "Unknown",
        "hostname": platform.node(),
        "timestamp": get_timestamp(),
    }


@app.get("/")
async def index() -> Any:
    index_path = Path(__file__).parent / "index.html"
    if index_path.exists():
        return FileResponse(index_path, media_type="text/html")
    return {
        "message": "ZombieLoad API Server",
        "version": "1.1.0",
        "endpoints": {
            "http": {
                "status": "GET /status",
                "attack_status": "GET /attack/status",
                "start": "POST /attack/start",
                "stop": "POST /attack/stop",
                "reset": "POST /attack/reset",
                "metadata": "GET /metadata",
            },
            "websocket": "WS /attack",
        },
    }


@app.websocket("/attack")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    active_websockets.append(websocket)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {
                        "type": "error",
                        "display": "Invalid JSON payload",
                        "render": "plain_text",
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            action = message.get("action")
            if action == "start":
                config = message.get("config", {})
                if not isinstance(config, dict):
                    config = {}
                req = AttackStartRequest(config=config)
                try:
                    await start_attack(req)
                    await websocket.send_json(
                        {
                            "type": "info",
                            "display": "Attack started from websocket action",
                            "render": "plain_text",
                            "timestamp": get_timestamp(),
                        }
                    )
                except HTTPException as e:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "display": str(e.detail),
                            "render": "plain_text",
                            "timestamp": get_timestamp(),
                        }
                    )
            elif action == "stop":
                await stop_attack()
            elif action == "reset":
                await reset_attack()
            else:
                await websocket.send_json(
                    {
                        "type": "error",
                        "display": f"Unknown action: {action}",
                        "render": "plain_text",
                        "timestamp": get_timestamp(),
                    }
                )
    except WebSocketDisconnect:
        pass
    finally:
        try:
            active_websockets.remove(websocket)
        except ValueError:
            pass


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 3030))
    uvicorn.run("main:app", host="0.0.0.0", port=port, log_level="info")
