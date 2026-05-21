import asyncio
import datetime
import os
import platform
from typing import Any, Dict, List, Optional

import pexpect
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="VMScape Attack API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

attack_process: Optional[pexpect.spawn] = None
attack_reader_task: Optional[asyncio.Task] = None
active_websockets: List[WebSocket] = []
attack_lock = asyncio.Lock()
last_report: Dict[str, Any] = {}


class StartRequest(BaseModel):
    config: Dict[str, Any] = Field(default_factory=dict)


def get_timestamp() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


async def force_cleanup_vms() -> None:
    loop = asyncio.get_event_loop()

    def _do_clean() -> None:
        pwd = os.environ.get("VMSCAPE_SUDO_PWD", "")
        try:
            child = pexpect.spawn("sudo pkill -9 -f '(qemu-system-x86_64|systemd-nspawn)'", encoding="utf-8")
            idx = child.expect([r"\[sudo\].*?:", r"密码", r"password", pexpect.EOF, pexpect.TIMEOUT], timeout=3)
            if idx in (0, 1, 2):
                child.sendline(pwd)
                child.expect(pexpect.EOF)
        except Exception:
            pass

    await loop.run_in_executor(None, _do_clean)


async def broadcast_ws_message(msg: Dict[str, Any]) -> None:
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


def _phase_enriched(payload: Dict[str, Any], phase_name: str, phase_id: int, display: str, render: str) -> Dict[str, Any]:
    payload["phase_name"] = phase_name
    payload["phase_index"] = int(phase_id) + 1
    payload["display"] = display
    payload["render"] = render
    payload.setdefault("timestamp", get_timestamp())
    return payload


async def _emit_report_and_complete(
    success: bool,
    message: str,
    phase_times: Dict[str, float],
    leaked_secrets: List[str],
    execution_ok: bool = True,
) -> None:
    global last_report
    total_time = sum(phase_times.values()) if phase_times else 0.0

    report_lines = [
        "# VMScape 检测报告",
        "",
        f"- 生成时间: {get_timestamp()}",
        f"- 漏洞结论: {'存在漏洞' if success else '未确认漏洞'}",
        f"- 运行状态: {'成功' if execution_ok else '失败'}",
        f"- 总耗时(秒): {total_time:.3f}",
        f"- 结束说明: {message}",
        "",
        "## 分阶段耗时",
    ]
    if phase_times:
        for name, value in phase_times.items():
            report_lines.append(f"- {name}: {value:.3f}s")
    else:
        report_lines.append("- 无可用阶段耗时")

    report_lines.append("")
    report_lines.append("## 实际窃取到的信息 (关键输出)")
    report_lines.append("")
    report_lines.append("- 预期窃取目标: 'success! you have got the secret data! 123456789123456789123456789'")
    report_lines.append("")
    report_lines.append("- 实际输出:")
    if leaked_secrets:
        for idx, secret in enumerate(leaked_secrets[-10:], start=1):
            report_lines.append(f"{idx}. {secret}")
    else:
        report_lines.append("- 无 secret_leaked 事件")

    report_md = "\n".join(report_lines)

    await broadcast_ws_message(
        {
            "type": "report_file",
            "phase": "report_generation",
            "phase_id": 8,
            "phase_name": "report_generation",
            "phase_index": 9,
            "display": "VMScape 报告已生成",
            "render": "markdown",
            "report_file": {
                "name": "vmscape_report.md",
                "format": "markdown",
                "content": report_md,
            },
            "timestamp": get_timestamp(),
        }
    )

    report_obj = {
        "report_id": f"vmscape-{int(datetime.datetime.utcnow().timestamp())}",
        "module": "vmscape_project",
        "success": success,
        "execution_ok": execution_ok,
        "started_at": None,
        "finished_at": get_timestamp(),
        "summary": message,
        "findings": [{"type": "phase_times", "data": phase_times}],
        "artifacts": [{"name": "vmscape_report.md", "format": "markdown"}],
    }
    last_report = report_obj

    await broadcast_ws_message(
        {
            "type": "attack_complete",
            "success": success,
            "message": message,
            "total_time_seconds": total_time,
            "phase_times": phase_times,
            "report": report_obj,
            "timestamp": get_timestamp(),
        }
    )


async def read_process_output(process: pexpect.spawn) -> None:
    global attack_process
    current_phase = "initialize"
    current_phase_id = 0
    total_times: Dict[str, float] = {}
    leaked_secrets: List[str] = []
    execution_ok = True
    vulnerability_present = False
    final_message = "Attack finished"

    phase_map = {
        "initialize": 0,
        "break code ASLR": 1,
        "search reload buffer": 2,
        "L3 eviction sets": 3,
        "find qemu objects": 4,
        "find qemu secret object": 5,
        "parse secret object": 6,
        "leak the raw data": 7,
    }

    last_output_time = datetime.datetime.utcnow().timestamp()

    try:
        while True:
            await asyncio.sleep(0.01)

            current_time = datetime.datetime.utcnow().timestamp()
            if current_time - last_output_time > 10.0:
                last_output_time = current_time
                if attack_process and attack_process.isalive():
                    await broadcast_ws_message(
                        {
                            "type": "heartbeat",
                            "message": "Backend is still working diligently. This phase may take some time...",
                            "timestamp": get_timestamp(),
                        }
                    )

            try:
                line = process.readline()
                if not line:
                    break
                line = line.strip()
                last_output_time = datetime.datetime.utcnow().timestamp()
            except pexpect.EOF:
                break
            except pexpect.TIMEOUT:
                continue

            if not line:
                continue

            if "[ERROR]" in line or "Segmentation fault" in line or "Not hitting it right" in line or "core dumped" in line:
                execution_ok = False
                final_message = "Attack missed due to side-channel noise. Waiting for restart..."
                await broadcast_ws_message(
                    {
                        "type": "error",
                        "message": f"Exploit failed or crashed: {line}",
                        "timestamp": get_timestamp(),
                    }
                )
                break

            if line.startswith("### ") and line.endswith(" ###"):
                phase_raw = line.replace("### ", "").replace(" ###", "")
                current_phase = phase_raw.replace(" ", "_").lower()
                current_phase_id = phase_map.get(phase_raw, 0)
                await broadcast_ws_message(
                    _phase_enriched(
                        {
                            "type": "phase_start",
                            "phase": current_phase,
                            "phase_id": current_phase_id,
                        },
                        current_phase,
                        current_phase_id,
                        f"进入阶段: {phase_raw}",
                        "plain_text",
                    )
                )
                continue

            if "time =" in line:
                try:
                    time_val = float(line.split("=")[1].replace("s", "").strip())
                    total_times[current_phase] = time_val
                    await broadcast_ws_message(
                        _phase_enriched(
                            {
                                "type": "phase_complete",
                                "phase": current_phase,
                                "phase_id": current_phase_id,
                                "result": {"time_seconds": time_val},
                            },
                            current_phase,
                            current_phase_id,
                            f"阶段完成: {current_phase}",
                            "plain_text",
                        )
                    )
                except Exception:
                    pass
                continue

            if line.startswith("search at "):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    current_addr = parts[0].replace("search at ", "").strip()
                    dots = len(parts[1].strip())
                    await broadcast_ws_message(
                        _phase_enriched(
                            {
                                "type": "phase_progress",
                                "phase": current_phase,
                                "phase_id": current_phase_id,
                                "progress": {"current": current_addr, "dots": dots},
                                "message": line,
                            },
                            current_phase,
                            current_phase_id,
                            line,
                            "plain_text",
                        )
                    )
                continue

            if line.startswith("victim at "):
                addr = line.replace("victim at ", "").strip()
                await broadcast_ws_message(
                    {
                        "type": "discovery",
                        "discovery_type": "victim_address",
                        "data": {"address": addr, "verified": True},
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            if line.startswith("buffer at "):
                addr = line.replace("buffer at ", "").strip()
                await broadcast_ws_message(
                    {
                        "type": "discovery",
                        "discovery_type": "reload_buffer",
                        "data": {"address": addr, "verified": True},
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            if line.startswith("build: ") or line.startswith("optimizing set: "):
                await broadcast_ws_message(
                    _phase_enriched(
                        {
                            "type": "eviction_set_progress",
                            "phase": "l3_eviction_sets",
                            "phase_id": 3,
                            "progress": {"message": line},
                        },
                        "l3_eviction_sets",
                        3,
                        line,
                        "plain_text",
                    )
                )
                continue

            if line.startswith("root = "):
                addr = line.split("=")[1].strip()
                await broadcast_ws_message(
                    {
                        "type": "qemu_object_found",
                        "object_type": "root",
                        "address": addr,
                        "details": {},
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            if line.startswith("objects = "):
                addr = line.split("=")[1].strip()
                await broadcast_ws_message(
                    {
                        "type": "qemu_object_found",
                        "object_type": "objects",
                        "address": addr,
                        "details": {},
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            if line.startswith("secret_object = "):
                addr = line.split("=")[1].strip()
                await broadcast_ws_message(
                    {
                        "type": "secret_object_found",
                        "address": addr,
                        "details": {},
                        "timestamp": get_timestamp(),
                    }
                )
                continue

            if current_phase == "leak_the_raw_data" and "success!" in line:
                vulnerability_present = True
                leaked_secrets.append(line)
                await broadcast_ws_message(
                    {
                        "type": "secret_leaked",
                        "secret_data": line,
                        "timestamp": get_timestamp(),
                    }
                )

        if execution_ok and vulnerability_present:
            final_message = "Secret leak observed: vulnerability confirmed"
        elif execution_ok:
            final_message = "Attack finished but no secret leak evidence was observed"

        await _emit_report_and_complete(vulnerability_present, final_message, total_times, leaked_secrets, execution_ok=execution_ok)
    except Exception as e:
        await broadcast_ws_message({"type": "error", "message": f"Server process reading error: {str(e)}", "timestamp": get_timestamp()})
        await _emit_report_and_complete(False, f"Reader error: {e}", total_times, leaked_secrets, execution_ok=False)
    finally:
        attack_process = None


async def attack_runner_task(config: Dict[str, Any]) -> None:
    global attack_process
    try:
        await force_cleanup_vms()

        boot_timeout_cfg = config.get("boot_timeout_sec")
        boot_timeout: Optional[float]
        if boot_timeout_cfg is None:
            boot_timeout = None
        else:
            try:
                boot_timeout = float(boot_timeout_cfg)
            except Exception:
                boot_timeout = None

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        container_script = os.path.join(base_dir, "vmscape", "container.sh")
        cmd = f"bash {container_script} bash ./guest/run-vm.sh"
        attack_process = pexpect.spawn(cmd, encoding="utf-8", timeout=None, cwd=os.path.join(base_dir, "vmscape"))

        await broadcast_ws_message(
            {
                "type": "phase_progress",
                "phase": "environment_build",
                "phase_id": 0,
                "phase_name": "environment_build",
                "phase_index": 1,
                "progress": {"percent": 10},
                "display": "启动 VMScape 容器与虚拟机",
                "render": "progress_bar",
                "timestamp": get_timestamp(),
            }
        )

        loop = asyncio.get_event_loop()

        def wait_for_prompt() -> None:
            idx = attack_process.expect([r"\[sudo\].*?:", r"密码", r"password", r"/mnt # ", r"/ # "], timeout=boot_timeout)
            if idx in (0, 1, 2):
                pwd = os.environ.get("VMSCAPE_SUDO_PWD", "")
                if not pwd:
                    raise RuntimeError("sudo password required: set VMSCAPE_SUDO_PWD before starting vmscape")
                attack_process.sendline(pwd)
                attack_process.expect([r"/mnt # ", r"/ # "], timeout=boot_timeout)

        wait_task = loop.run_in_executor(None, wait_for_prompt)
        start_ts = datetime.datetime.utcnow().timestamp()
        while not wait_task.done():
            elapsed = max(0.0, datetime.datetime.utcnow().timestamp() - start_ts)
            if boot_timeout and boot_timeout > 0:
                ratio = min(1.0, elapsed / boot_timeout)
                percent = 10 + int(ratio * 55)
                display = f"等待 Guest 启动... {elapsed:.0f}s/{boot_timeout:.0f}s"
            else:
                percent = min(65, 10 + int(elapsed * 2))
                display = f"等待 Guest 启动... {elapsed:.0f}s"
            await broadcast_ws_message(
                {
                    "type": "phase_progress",
                    "phase": "environment_build",
                    "phase_id": 0,
                    "phase_name": "environment_build",
                    "phase_index": 1,
                    "progress": {"percent": percent},
                    "display": display,
                    "render": "progress_bar",
                    "timestamp": get_timestamp(),
                }
            )
            await asyncio.sleep(2)
        await wait_task

        await broadcast_ws_message(
            {
                "type": "phase_progress",
                "phase": "environment_build",
                "phase_id": 0,
                "phase_name": "environment_build",
                "phase_index": 1,
                "progress": {"percent": 70},
                "display": "Guest 启动完成，准备运行 attack",
                "render": "progress_bar",
                "timestamp": get_timestamp(),
            }
        )

        attack_process.sendline("cd /mnt && ./attack")

        await broadcast_ws_message(
            {
                "type": "phase_progress",
                "phase": "environment_build",
                "phase_id": 0,
                "phase_name": "environment_build",
                "phase_index": 1,
                "progress": {"percent": 100},
                "display": "环境依赖构建完成",
                "render": "progress_bar",
                "timestamp": get_timestamp(),
            }
        )

        await read_process_output(attack_process)
    except pexpect.EOF:
        await broadcast_ws_message({"type": "error", "message": "VM exited unexpectedly.", "timestamp": get_timestamp()})
        await _emit_report_and_complete(False, "VM exited unexpectedly", {}, [])
        attack_process = None
    except pexpect.TIMEOUT:
        timeout_hint = config.get("boot_timeout_sec")
        msg = "Timeout while waiting for Guest VM to boot."
        if timeout_hint is not None:
            msg = f"{msg} boot_timeout_sec={timeout_hint}"
        await broadcast_ws_message({"type": "error", "message": msg, "timestamp": get_timestamp()})
        await _emit_report_and_complete(False, msg, {}, [])
        attack_process = None
    except Exception as e:
        await broadcast_ws_message({"type": "error", "message": str(e), "timestamp": get_timestamp()})
        await _emit_report_and_complete(False, str(e), {}, [])
        attack_process = None


@app.get("/attack/status")
async def get_attack_status() -> Dict[str, Any]:
    running = bool(attack_process and attack_process.isalive())
    return {
        "status": "running" if running else "idle",
        "timestamp": get_timestamp(),
        "message": "VMScape attack service ready",
        "version": "2.0.0",
        "report": last_report,
    }


@app.post("/attack/start")
async def start_attack(req: StartRequest) -> Dict[str, Any]:
    global attack_reader_task
    async with attack_lock:
        if attack_process and attack_process.isalive():
            return {"status": "running", "message": "Attack is already running", "timestamp": get_timestamp()}
        attack_reader_task = asyncio.create_task(attack_runner_task(req.config))
        return {"status": "running", "message": "Attack execution task launched", "timestamp": get_timestamp()}


@app.post("/attack/stop")
async def stop_attack() -> Dict[str, Any]:
    global attack_process
    async with attack_lock:
        if attack_process and attack_process.isalive():
            attack_process.terminate(force=True)
            attack_process = None
        await force_cleanup_vms()
    return {"status": "stopped", "message": "Attack stopped successfully", "timestamp": get_timestamp()}


@app.post("/attack/reset")
async def reset_attack() -> Dict[str, Any]:
    global attack_process, last_report
    async with attack_lock:
        if attack_process and attack_process.isalive():
            attack_process.terminate(force=True)
            attack_process = None
        await force_cleanup_vms()
        last_report = {}
    return {"status": "reset", "message": "Attack state reset successfully", "timestamp": get_timestamp()}


@app.get("/metadata")
async def get_metadata() -> Dict[str, Any]:
    return {
        "os": platform.system() + " " + platform.release(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu": platform.processor(),
        "hostname": platform.node(),
        "timestamp": get_timestamp(),
    }


@app.websocket("/attack")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    active_websockets.append(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # 兼容手工测试：允许通过 WS 控制 start/stop
            try:
                import json

                msg = json.loads(data)
                action = msg.get("action")
                if action == "start":
                    await start_attack(StartRequest(config=msg.get("config", {})))
                elif action == "stop":
                    await stop_attack()
            except Exception:
                continue
    except WebSocketDisconnect:
        if websocket in active_websockets:
            active_websockets.remove(websocket)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "4037"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
