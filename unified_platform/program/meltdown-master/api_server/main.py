import asyncio
import datetime
import json
import os
import platform
import uuid
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


MODULE_NAME = "meltdown"
KNOWN_DEMOS = {
    "test",
    "kaslr",
    "reliability",
    "secret",
    "physical_reader",
    "memory_filler",
    "memdump",
}

app = FastAPI(title="Meltdown PoC Attack API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

attack_process: Optional[asyncio.subprocess.Process] = None
process_task: Optional[asyncio.Task] = None
active_websockets: List[WebSocket] = []

attack_state: Dict[str, Any] = {
    "status": "idle",
    "current_demo": None,
    "current_config": {},
    "started_at": None,
    "finished_at": None,
    "stop_requested": False,
    "error": None,
    "last_execution": None,
    "last_report": None,
}
current_run: Dict[str, Any] = {
    "run_id": None,
    "demo": None,
    "args": [],
    "config": {},
    "started_at": None,
    "finished_at": None,
    "output_lines": [],
    "discoveries": [],
    "report": None,
    "return_code": None,
    "stop_requested": False,
}

DEFAULT_POC_ROOT = os.path.join(os.path.dirname(__file__), "poc")
POC_ROOT = os.environ.get("MELTDOWN_POC_ROOT", DEFAULT_POC_ROOT)


class AttackStartRequest(BaseModel):
    demo: Optional[str] = None
    args: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None


def get_timestamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def reset_run_context() -> None:
    current_run.update(
        {
            "run_id": None,
            "demo": None,
            "args": [],
            "config": {},
            "started_at": None,
            "finished_at": None,
            "output_lines": [],
            "discoveries": [],
            "report": None,
            "return_code": None,
            "stop_requested": False,
        }
    )


def append_output_line(line: str) -> None:
    output_lines = current_run.setdefault("output_lines", [])
    output_lines.append(line)
    if len(output_lines) > 200:
        del output_lines[: len(output_lines) - 200]


def normalize_start_request(req: AttackStartRequest) -> tuple[str, List[str], Dict[str, Any]]:
    config: Dict[str, Any] = dict(req.config or {})

    if req.demo and "demo" not in config:
        config["demo"] = req.demo
    if req.args is not None and "args" not in config:
        config["args"] = req.args

    demo = config.get("demo")
    if not isinstance(demo, str) or not demo:
        attack_types = config.get("attack_types")
        if isinstance(attack_types, list):
            for candidate in attack_types:
                if isinstance(candidate, str) and candidate in KNOWN_DEMOS:
                    demo = candidate
                    break

    if not isinstance(demo, str) or not demo:
        profile = config.get("profile")
        if isinstance(profile, str) and profile in KNOWN_DEMOS:
            demo = profile

    if not isinstance(demo, str) or not demo:
        demo = "test"

    raw_args = config.get("args") or []
    if not isinstance(raw_args, list):
        raw_args = [raw_args]
    args = [str(arg) for arg in raw_args]
    return demo, args, config


def build_status_payload() -> Dict[str, Any]:
    alive = attack_process is not None and attack_process.returncode is None
    status = attack_state["status"]
    if alive:
        status = "running"
    return {
        "status": status,
        "current_demo": attack_state["current_demo"],
        "started_at": attack_state["started_at"],
        "finished_at": attack_state["finished_at"],
        "current_config": attack_state["current_config"],
        "last_execution": attack_state["last_execution"],
        "last_report": attack_state["last_report"],
        "pid": attack_process.pid if alive else None,
        "timestamp": get_timestamp(),
    }


def summarize_execution() -> Dict[str, Any]:
    output_lines = current_run.get("output_lines", [])
    discoveries = current_run.get("discoveries", [])
    return {
        "run_id": current_run.get("run_id"),
        "module": MODULE_NAME,
        "demo": current_run.get("demo"),
        "args": current_run.get("args", []),
        "started_at": current_run.get("started_at"),
        "finished_at": current_run.get("finished_at"),
        "return_code": current_run.get("return_code"),
        "success": current_run.get("return_code") == 0,
        "output_line_count": len(output_lines),
        "discovery_count": len(discoveries),
        "last_output_lines": output_lines[-10:],
    }


def build_report_markdown() -> str:
    execution = summarize_execution()
    findings = current_run.get("discoveries", [])
    lines = [
        f"# {MODULE_NAME} 运行报告",
        "",
        f"- 演示: {execution['demo']}",
        f"- 参数: {' '.join(execution['args']) if execution['args'] else '(none)'}",
        f"- 开始时间: {execution['started_at']}",
        f"- 结束时间: {execution['finished_at']}",
        f"- 返回码: {execution['return_code']}",
        f"- 是否成功: {execution['success']}",
        f"- 输出行数: {execution['output_line_count']}",
        f"- 关键发现数: {execution['discovery_count']}",
        "",
        "## 关键发现",
    ]

    if findings:
        for item in findings:
            lines.append(f"- {json.dumps(item, ensure_ascii=False)}")
    else:
        lines.append("- 未提取到结构化发现。")

    lines.extend(
        [
            "",
            "## 最近输出",
            "```",
            *execution["last_output_lines"],
            "```",
        ]
    )
    return "\n".join(lines)


async def broadcast_ws_message(msg: Dict[str, Any]) -> None:
    payload = dict(msg)
    payload.setdefault("timestamp", get_timestamp())
    for ws in active_websockets.copy():
        try:
            await ws.send_json(payload)
        except Exception:
            try:
                active_websockets.remove(ws)
            except ValueError:
                pass


async def emit_phase_start(phase_index: int, phase_name: str, display: str, render: str = "plain_text") -> None:
    await broadcast_ws_message(
        {
            "type": "phase_start",
            "phase_index": phase_index,
            "phase_name": phase_name,
            "display": display,
            "render": render,
        }
    )


async def emit_phase_progress(
    phase_index: int,
    phase_name: str,
    display: str,
    progress: Dict[str, Any],
    render: str = "progress_bar",
) -> None:
    await broadcast_ws_message(
        {
            "type": "phase_progress",
            "phase_index": phase_index,
            "phase_name": phase_name,
            "display": display,
            "render": render,
            "progress": progress,
        }
    )


def parse_meltdown_output(line: str) -> Optional[Dict[str, Any]]:
    cleaned = line.strip()
    if not cleaned:
        return None

    lowered = cleaned.lower()

    if "Direct physical map offset" in cleaned or "Physical map offset" in cleaned:
        payload = cleaned.split(":", 1)[1].strip() if ":" in cleaned else ""
        return {
            "type": "discovery",
            "phase_index": 2,
            "phase_name": "execution",
            "discovery_type": "physical_map_offset",
            "data": {"offset": payload},
            "display": "已发现直接物理映射偏移",
            "render": "plain_text",
        }

    if cleaned.startswith("victim at "):
        return {
            "type": "discovery",
            "phase_index": 2,
            "phase_name": "execution",
            "discovery_type": "victim_address",
            "data": {"address": cleaned.replace("victim at ", "").strip()},
            "display": "已发现 victim 地址",
            "render": "plain_text",
        }

    if cleaned.startswith("buffer at "):
        return {
            "type": "discovery",
            "phase_index": 2,
            "phase_name": "execution",
            "discovery_type": "reload_buffer",
            "data": {"address": cleaned.replace("buffer at ", "").strip()},
            "display": "已发现 reload buffer 地址",
            "render": "plain_text",
        }

    if "Success rate" in cleaned:
        return {
            "type": "phase_progress",
            "phase_index": 2,
            "phase_name": "execution",
            "display": "正在统计运行结果",
            "render": "progress_bar",
            "progress": {"message": cleaned},
        }

    if cleaned.startswith("search at ") and ":" in cleaned:
        addr_part, dots_part = cleaned.split(":", 1)
        return {
            "type": "phase_progress",
            "phase_index": 2,
            "phase_name": "execution",
            "display": "正在搜索地址",
            "render": "progress_bar",
            "progress": {
                "current": addr_part.replace("search at ", "").strip(),
                "dots": len(dots_part.strip()),
            },
            "message": cleaned,
        }

    if "secret" in lowered or "read" in lowered:
        return {
            "type": "secret_leaked",
            "phase_index": 2,
            "phase_name": "execution",
            "secret_data": cleaned,
            "display": "捕获到可疑输出",
            "render": "plain_text",
        }

    return None


async def read_process_output(process: asyncio.subprocess.Process, demo: str) -> None:
    global attack_process, process_task

    if process.stdout is None:
        return

    while True:
        raw = await process.stdout.readline()
        if not raw:
            break

        text = raw.decode("utf-8", errors="ignore").rstrip("\n")
        append_output_line(text)

        await broadcast_ws_message({"type": "log", "line": text})

        event = parse_meltdown_output(text)
        if event:
            if event["type"] == "discovery":
                current_run.setdefault("discoveries", []).append(event)
            await broadcast_ws_message(event)

    return_code = await process.wait()
    finished_at = get_timestamp()

    current_run["finished_at"] = finished_at
    current_run["return_code"] = return_code

    report_id = str(uuid.uuid4())
    report_summary = {
        "report_id": report_id,
        "module": MODULE_NAME,
        "demo": demo,
        "success": return_code == 0,
        "started_at": current_run.get("started_at"),
        "finished_at": finished_at,
        "summary": f"Demo {demo} finished with return code {return_code}",
        "findings": current_run.get("discoveries", []),
        "artifacts": [{"name": "report.md", "format": "markdown"}],
    }
    report_markdown = build_report_markdown()

    current_run["report"] = {
        **report_summary,
        "report_file": {
            "name": "report.md",
            "format": "markdown",
            "content": report_markdown,
        },
    }

    attack_state["finished_at"] = finished_at
    attack_state["last_execution"] = summarize_execution()
    attack_state["last_report"] = report_summary
    attack_state["status"] = "stopped" if current_run.get("stop_requested") else ("idle" if return_code == 0 else "error")
    attack_state["error"] = None if return_code == 0 else f"Process exited with code {return_code}"

    await emit_phase_start(3, "analysis", "结果分析中", "animation")
    await emit_phase_progress(3, "analysis", "结果分析完成", {"percent": 100}, "progress_bar")
    await emit_phase_start(4, "report_generation", "生成报告中", "animation")
    await emit_phase_progress(4, "report_generation", "报告已生成", {"percent": 100}, "progress_bar")

    await broadcast_ws_message(
        {
            "type": "report_file",
            "phase_index": 4,
            "phase_name": "report_generation",
            "report_file": {
                "name": "report.md",
                "format": "markdown",
                "content": report_markdown,
            },
            "display": "报告已生成",
            "render": "markdown",
        }
    )

    await broadcast_ws_message(
        {
            "type": "attack_complete",
            "success": return_code == 0,
            "report": report_summary,
        }
    )

    attack_process = None
    process_task = None


async def run_poc_demo(demo: str, args: Optional[List[str]], config: Dict[str, Any]):
    global attack_process, process_task

    if attack_process is not None and attack_process.returncode is None:
        raise RuntimeError("已有攻击进程正在运行，请先停止。")

    bin_path = os.path.join(POC_ROOT, demo)
    if not os.path.isfile(bin_path):
        raise FileNotFoundError(f"PoC binary not found: {bin_path}")

    current_run.update(
        {
            "run_id": str(uuid.uuid4()),
            "demo": demo,
            "args": args or [],
            "config": config,
            "started_at": get_timestamp(),
            "finished_at": None,
            "output_lines": [],
            "discoveries": [],
            "report": None,
            "return_code": None,
            "stop_requested": False,
        }
    )

    attack_state["status"] = "running"
    attack_state["current_demo"] = demo
    attack_state["current_config"] = config
    attack_state["started_at"] = current_run["started_at"]
    attack_state["finished_at"] = None
    attack_state["stop_requested"] = False
    attack_state["error"] = None

    await emit_phase_start(1, "environment_build", "环境依赖检查中", "animation")
    await emit_phase_progress(1, "environment_build", "环境依赖检查完成", {"percent": 100}, "progress_bar")

    cmd = [bin_path] + (args or [])
    attack_process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )

    await emit_phase_start(2, "execution", f"启动 {demo} 演示", "animation")
    await broadcast_ws_message(
        {
            "type": "log",
            "line": f"Start demo {demo} with cmd: {' '.join(cmd)}",
        }
    )

    process_task = asyncio.create_task(read_process_output(attack_process, demo))
    return {
        "status": "running",
        "module": MODULE_NAME,
        "demo": demo,
        "args": args or [],
        "pid": attack_process.pid,
        "started_at": current_run["started_at"],
    }


async def emit_start_failure(demo: str, args: List[str], config: Dict[str, Any], reason: str) -> Dict[str, Any]:
    started_at = get_timestamp()
    finished_at = get_timestamp()

    current_run.update(
        {
            "run_id": str(uuid.uuid4()),
            "demo": demo,
            "args": args,
            "config": config,
            "started_at": started_at,
            "finished_at": finished_at,
            "output_lines": [reason],
            "discoveries": [],
            "report": None,
            "return_code": -1,
            "stop_requested": False,
        }
    )

    attack_state["status"] = "error"
    attack_state["current_demo"] = demo
    attack_state["current_config"] = config
    attack_state["started_at"] = started_at
    attack_state["finished_at"] = finished_at
    attack_state["stop_requested"] = False
    attack_state["error"] = reason

    await emit_phase_start(1, "environment_build", "环境依赖检查中", "animation")
    await emit_phase_progress(1, "environment_build", "环境依赖检查失败", {"percent": 100, "message": reason}, "progress_bar")
    await emit_phase_start(4, "report_generation", "生成报告中", "animation")

    report_id = str(uuid.uuid4())
    report_summary = {
        "report_id": report_id,
        "module": MODULE_NAME,
        "demo": demo,
        "success": False,
        "started_at": started_at,
        "finished_at": finished_at,
        "summary": reason,
        "findings": [],
        "artifacts": [{"name": "report.md", "format": "markdown"}],
    }
    report_markdown = build_report_markdown()

    attack_state["last_execution"] = summarize_execution()
    attack_state["last_report"] = report_summary

    await broadcast_ws_message(
        {
            "type": "report_file",
            "phase_index": 4,
            "phase_name": "report_generation",
            "report_file": {
                "name": "report.md",
                "format": "markdown",
                "content": report_markdown,
            },
            "display": "报告已生成",
            "render": "markdown",
        }
    )

    await broadcast_ws_message(
        {
            "type": "attack_complete",
            "success": False,
            "report": report_summary,
        }
    )

    return {
        "status": "running",
        "module": MODULE_NAME,
        "demo": demo,
        "args": args,
        "pid": None,
        "started_at": started_at,
        "warning": reason,
    }


async def stop_running_attack(force: bool = True) -> Dict[str, Any]:
    global attack_process

    if attack_process is None or attack_process.returncode is not None:
        attack_state["status"] = "idle" if attack_state["last_execution"] is None else attack_state["status"]
        return {"status": attack_state["status"], "timestamp": get_timestamp()}

    attack_state["stop_requested"] = True
    current_run["stop_requested"] = True

    try:
        attack_process.terminate()
    except ProcessLookupError:
        pass

    if force:
        try:
            await asyncio.wait_for(attack_process.wait(), timeout=5)
        except asyncio.TimeoutError:
            try:
                attack_process.kill()
            except ProcessLookupError:
                pass

    attack_state["status"] = "stopped"
    attack_state["finished_at"] = get_timestamp()
    return {"status": "stopped", "timestamp": get_timestamp()}


@app.get("/attack/status")
async def get_attack_status():
    return build_status_payload()


@app.get("/status")
async def get_status():
    return build_status_payload()


@app.post("/attack/start")
async def start_attack(req: AttackStartRequest):
    demo, args, config = normalize_start_request(req)
    try:
        return await run_poc_demo(demo, args, config)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        return await emit_start_failure(demo, args, config, str(e))


@app.post("/attack/stop")
async def stop_attack():
    return await stop_running_attack()


@app.post("/attack/reset")
async def reset_attack():
    await stop_running_attack()
    attack_state["status"] = "idle"
    attack_state["current_demo"] = None
    attack_state["current_config"] = {}
    attack_state["started_at"] = None
    attack_state["finished_at"] = None
    attack_state["stop_requested"] = False
    attack_state["error"] = None
    reset_run_context()
    return {"status": "idle", "message": "Attack state reset successfully", "timestamp": get_timestamp()}


@app.get("/metadata")
async def get_metadata():
    return {
        "module": MODULE_NAME,
        "os": platform.system(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu": platform.processor(),
        "hostname": platform.node(),
        "timestamp": get_timestamp(),
    }


@app.get("/poc_root")
async def get_poc_root():
    return {"poc_root": POC_ROOT}


@app.websocket("/attack")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.append(websocket)
    await websocket.send_json({"type": "status", "data": build_status_payload()})
    try:
        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
            except Exception:
                continue

            action = message.get("action")
            if action == "ping":
                await websocket.send_json({"type": "pong", "timestamp": get_timestamp()})
    except WebSocketDisconnect:
        if websocket in active_websockets:
            active_websockets.remove(websocket)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=3030, log_level="info")
