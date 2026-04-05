"""
RetBleed Attack Executor and Output Parser
Handles attack process management and real-time output parsing for WebSocket communication
"""

import asyncio
import datetime
import json
import logging
import os
import shlex
import uuid
import pexpect
from typing import Optional, Dict, List, Callable, Any

from config import config

logger = logging.getLogger(__name__)


class RetBleedAttackExecutor:
    """Manages RetBleed attack execution and output parsing"""
    def __init__(self, on_message: Callable[[Dict[str, Any]], Any]):
        self.on_message = on_message
        self.process: Optional[pexpect.spawn] = None
        self.is_running = False
        self.stopped_by_user = False
        self.total_times: Dict[str, float] = {}
        self.results: Dict[str, Any] = {}
        self.current_phase: Optional[str] = None
        self.current_phase_id: int = 0
        self.current_phase_started_at: Optional[str] = None
        self.last_output_time: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
        self.last_command: Optional[str] = None
        self.raw_output: List[str] = []
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.last_error: Optional[str] = None
        self.last_execution_summary: Optional[Dict[str, Any]] = None
        self.last_report_summary: Optional[Dict[str, Any]] = None
        self.last_report_markdown: Optional[str] = None
        self._progress_task: Optional[asyncio.Task] = None

    def get_timestamp(self) -> str:
        return datetime.datetime.now(datetime.timezone.utc).isoformat() + "Z"

    def _phase_index_for(self, phase_name: Optional[str]) -> int:
        phase_map = {
            "environment_build": 1,
            "kernel_module_load": 2,
            "poc_execution": 3,
            "report_generation": 4,
        }
        return phase_map.get(phase_name or "", 0)

    def _phase_display(self, phase_name: str) -> str:
        return {
            "environment_build": "环境依赖构建中",
            "kernel_module_load": "内核模块加载中",
            "poc_execution": "PoC 执行中",
            "report_generation": "报告生成中",
        }.get(phase_name, phase_name)

    def _phase_render(self, phase_name: str) -> str:
        return {
            "environment_build": "progress_bar",
            "kernel_module_load": "animation",
            "poc_execution": "animation",
            "report_generation": "markdown",
        }.get(phase_name, "plain_text")

    async def _emit_phase_event(self, event_type: str, phase_name: str, **payload: Any) -> None:
        message = {
            "type": event_type,
            "phase_name": phase_name,
            "phase_index": self._phase_index_for(phase_name),
            "display": payload.pop("display", self._phase_display(phase_name)),
            "render": payload.pop("render", self._phase_render(phase_name)),
            "timestamp": self.get_timestamp(),
        }
        message.update(payload)
        await self.on_message(message)

    async def _emit_environment_progress(self) -> None:
        progress_points = [5, 18, 35, 52, 68, 84, 96]
        try:
            for percent in progress_points:
                if not self.is_running or self.current_phase not in {None, "environment_build"}:
                    break
                await self._emit_phase_event(
                    "phase_progress",
                    "environment_build",
                    progress={"percent": percent},
                    display="环境依赖构建中",
                    render="progress_bar",
                )
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.debug(f"Environment progress task ended early: {exc}")

    async def start_attack(self, custom_args: Optional[List[str]] = None) -> bool:
        try:
            self.stopped_by_user = False
            self.last_error = None
            self.started_at = self.get_timestamp()
            self.finished_at = None
            self.last_execution_summary = None
            self.last_report_summary = None
            self.last_report_markdown = None
            self.is_running = True
            self.total_times = {}
            self.results = {}
            self.raw_output = []
            self.current_phase = "environment_build"
            self.current_phase_id = self._phase_index_for(self.current_phase)
            self.current_phase_started_at = self.started_at

            attack_cmd = self._build_attack_command(custom_args)
            self.last_command = attack_cmd
            logger.info(f"Starting RetBleed attack: {attack_cmd}")

            await self.on_message({
                "type": "attack_start",
                "module": "RetBleed_project",
                "command": attack_cmd,
                "timestamp": self.get_timestamp(),
                "message": "RetBleed attack process initiated"
            })

            await self._emit_phase_event(
                "phase_start",
                "environment_build",
                progress={"percent": 5},
                display="环境依赖构建中",
                render="progress_bar",
            )
            self._progress_task = asyncio.create_task(self._emit_environment_progress())

            shell_cmd = f"stdbuf -oL -eL {attack_cmd}"
            self.process = pexpect.spawn('/bin/bash', ['-lc', shell_cmd], encoding='utf-8', timeout=350)

            asyncio.create_task(self._read_process_output())
            return True
        except Exception as e:
            logger.error(f"Failed to start attack: {e}")
            self.last_error = str(e)
            await self.on_message({
                "type": "error",
                "message": f"Failed to start attack process: {str(e)}",
                "timestamp": self.get_timestamp()
            })
            self.is_running = False
            if self._progress_task:
                self._progress_task.cancel()
            return False

    def _build_attack_command(self, custom_args: Optional[List[str]] = None) -> str:
        if config.ATTACK_SCRIPT and os.path.isfile(config.ATTACK_SCRIPT):
            cmd = f"bash {shlex.quote(config.ATTACK_SCRIPT)}"
            if custom_args:
                cmd += " " + " ".join(shlex.quote(str(arg)) for arg in custom_args)
            return cmd

        exp_root = config.EXPERIMENTS_ROOT
        prog_path = os.path.join(exp_root, config.ATTACK_PROG_PATH)

        if config.TASKSET_ENABLED:
            cmd = f"taskset -c {config.CPU_CORE} {shlex.quote(prog_path)}"
        else:
            cmd = shlex.quote(prog_path)

        if custom_args:
            cmd += " " + " ".join(shlex.quote(str(arg)) for arg in custom_args)

        return cmd

    async def stop_attack(self) -> bool:
        try:
            self.stopped_by_user = True
            if self.process and self.process.isalive():
                self.process.terminate(force=True)
                self.is_running = False
                if self._progress_task:
                    self._progress_task.cancel()
                await self.on_message({
                    "type": "attack_stopped",
                    "timestamp": self.get_timestamp(),
                    "message": "RetBleed attack process terminated"
                })
                return True
        except Exception as e:
            logger.error(f"Error stopping attack: {e}")
        return False

    async def reset_state(self) -> bool:
        try:
            await self.stop_attack()
            self.total_times = {}
            self.results = {}
            self.current_phase = None
            self.current_phase_id = 0
            self.current_phase_started_at = None
            self.last_execution_summary = None
            self.last_report_summary = None
            self.last_report_markdown = None
            self.last_error = None
            self.started_at = None
            self.finished_at = None
            self.stopped_by_user = False

            await self.on_message({
                "type": "state_reset",
                "timestamp": self.get_timestamp(),
                "message": "RetBleed attack state reset"
            })
            return True
        except Exception as e:
            logger.error(f"Error resetting state: {e}")
            return False

    async def _read_process_output(self):
        try:
            while self.is_running and self.process and self.process.isalive():
                await asyncio.sleep(0.01)
                line = self.process.readline()
                if not line:
                    break
                line = line.rstrip("\n")
                print(line)
                self.raw_output.append(line)

                # basic error detection and event emission
                if any(err in line for err in config.LOG_PATTERNS["error_keywords"]):
                    self.last_error = line
                    await self.on_message({"type": "error", "message": f"Attack error: {line}", "timestamp": self.get_timestamp()})
                    break

                if line.startswith("### ") and line.endswith(" ###"):
                    phase_raw = line.replace("### ", "").replace(" ###", "")
                    self.current_phase = phase_raw.replace(" ", "_").lower()
                    self.current_phase_id = self._phase_index_for(self.current_phase)
                    self.current_phase_started_at = self.get_timestamp()
                    await self._emit_phase_event("phase_start", self.current_phase, raw_phase=phase_raw)
                    continue

                if "time =" in line:
                    try:
                        time_val = float(line.split("=")[1].replace("s", "").strip())
                        if self.current_phase:
                            self.total_times[self.current_phase] = time_val
                        await self._emit_phase_event("phase_complete", self.current_phase or "poc_execution", result={"time_seconds": time_val})
                    except Exception:
                        pass
                    continue

                if "Got signal" in line or "Speculative" in line or "leak" in line.lower():
                    await self.on_message({"type": "result_line", "message": line, "timestamp": self.get_timestamp()})
                    continue

                if line.startswith("[-] "):
                    message = line.replace("[-] ", "").strip()
                    await self.on_message({"type": "status_message", "message": message, "timestamp": self.get_timestamp()})
                    continue

                if line:
                    await self.on_message({"type": "log_line", "message": line, "timestamp": self.get_timestamp()})

        except Exception as e:
            logger.error(f"Error reading process output: {e}")
            self.last_error = str(e)
            await self.on_message({"type": "error", "message": f"Output reading error: {str(e)}", "timestamp": self.get_timestamp()})

        finally:
            self.is_running = False
            self.finished_at = self.get_timestamp()
            if self._progress_task:
                self._progress_task.cancel()
            self.results = {"output": self.raw_output}
            success = bool(self.raw_output) and not self.stopped_by_user and not self.last_error
            summary = self._build_execution_summary(success)
            report_markdown = self._build_report_markdown(summary)
            report_obj = {
                "report_id": str(uuid.uuid4()),
                "module": "RetBleed_project",
                "success": success,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "summary": summary["summary"],
                "findings": summary["findings"],
                "artifacts": summary["artifacts"],
            }
            self.last_execution_summary = summary
            self.last_report_summary = report_obj
            self.last_report_markdown = report_markdown
            await self.on_message({
                "type": "report_file",
                "phase_index": 4,
                "phase_name": "report_generation",
                "display": "报告已生成",
                "render": "markdown",
                "report_file": {
                    "name": "retbleed_report.md",
                    "format": "markdown",
                    "content": report_markdown,
                },
                "timestamp": self.get_timestamp(),
            })
            await self.on_message({
                "type": "attack_complete",
                "success": success,
                "report": report_obj,
                "timestamp": self.get_timestamp()
            })

    def _build_execution_summary(self, success: bool) -> Dict[str, Any]:
        total_time_seconds = sum(self.total_times.values()) if self.total_times else 0
        status = "success" if success else ("error" if self.last_error else "stopped" if self.stopped_by_user else "completed")
        summary_text = "RetBleed PoC 执行完成"
        if self.stopped_by_user:
            summary_text = "RetBleed PoC 已停止"
        elif self.last_error:
            summary_text = f"RetBleed PoC 执行失败: {self.last_error}"

        findings: List[Dict[str, Any]] = []
        if self.total_times:
            findings.append({"type": "phase_times", "data": self.total_times})
        if self.raw_output:
            findings.append({"type": "output_lines", "count": len(self.raw_output)})

        artifacts = [
            {"name": "retbleed_report.md", "format": "markdown"},
            {"name": "retbleed_output.log", "format": "text"},
        ]

        return {
            "status": status,
            "summary": summary_text,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total_time_seconds": total_time_seconds,
            "phase_times": self.total_times,
            "command": self.last_command,
            "findings": findings,
            "artifacts": artifacts,
        }

    def _build_report_markdown(self, summary: Dict[str, Any]) -> str:
        output_excerpt = self.raw_output[-200:] if self.raw_output else ["No process output captured."]
        phase_lines = ["- 无可用阶段耗时"]
        if self.total_times:
            phase_lines = [f"- {name}: {time_value:.3f}s" for name, time_value in self.total_times.items()]

        report_lines = [
            "# RetBleed 检测报告",
            "",
            f"- 模块: RetBleed_project",
            f"- 状态: {summary['status']}",
            f"- 启动时间: {summary['started_at'] or 'unknown'}",
            f"- 结束时间: {summary['finished_at'] or 'unknown'}",
            f"- 总耗时(秒): {summary['total_time_seconds']:.3f}",
            f"- 执行命令: {summary['command'] or 'unknown'}",
            f"- 说明: {summary['summary']}",
            "",
            "## 阶段耗时",
            *phase_lines,
            "",
            "## 原始输出",
            "```text",
            *output_excerpt,
            "```",
        ]
        return "\n".join(report_lines)
