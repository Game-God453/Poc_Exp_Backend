"""
GhostRace Attack Executor and Output Parser
Handles attack process management and real-time output parsing for WebSocket communication
"""

import asyncio
import datetime
import json
import logging
import os
import pexpect
import re
from typing import Optional, Dict, List, Callable, Any

from config import config

logger = logging.getLogger(__name__)


class GhostRaceAttackExecutor:
    """Manages GhostRace attack execution and output parsing"""
    def __init__(self, on_message: Callable[[Dict[str, Any]], Any]):
        self.on_message = on_message
        self.process: Optional[pexpect.spawn] = None
        self.is_running = False
        self.total_times: Dict[str, float] = {}
        self.results: Dict[str, Any] = {}
        self.current_phase: Optional[str] = None
        self.current_phase_id: int = 0
        self.last_output_time: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
        self.last_command: Optional[str] = None
        self.raw_output: List[str] = []
        self.attack_started_at: Optional[str] = None
        self.last_execution_summary: Optional[Dict[str, Any]] = None
        self.last_report_summary: Optional[Dict[str, Any]] = None
        self.last_error: Optional[str] = None
        self.stop_requested: bool = False

    def get_timestamp(self) -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    async def start_attack(self, custom_args: Optional[List[str]] = None) -> bool:
        try:
            self.is_running = True
            self.total_times = {}
            self.results = {}
            self.raw_output = []
            self.last_error = None
            self.stop_requested = False
            self.attack_started_at = self.get_timestamp()
            self.last_execution_summary = {
                "status": "running",
                "started_at": self.attack_started_at,
                "finished_at": None,
                "summary": "GhostRace attack started",
                "total_time_seconds": 0,
                "phase_times": {},
            }

            attack_cmd = self._build_attack_command(custom_args)
            self.last_command = attack_cmd
            logger.info(f"Starting GhostRace attack: {attack_cmd}")

            # Broadcast attack_start with command for clients
            await self.on_message({
                "type": "attack_start",
                "command": attack_cmd,
                "timestamp": self.get_timestamp(),
                "message": "GhostRace attack process initiated"
            })

            await self.on_message({
                "type": "phase_progress",
                "phase_name": "environment_build",
                "phase_index": 1,
                "progress": {"percent": 0},
                "display": "环境依赖构建中",
                "render": "progress_bar",
                "timestamp": self.get_timestamp()
            })

            await self.on_message({
                "type": "phase_start",
                "phase": "environment_build",
                "phase_name": "environment_build",
                "phase_index": 1,
                "display": "环境依赖构建中",
                "render": "progress_bar",
                "timestamp": self.get_timestamp(),
            })

            for percent in (25, 50, 75, 100):
                await asyncio.sleep(0.2)
                await self.on_message({
                    "type": "phase_progress",
                    "phase_name": "environment_build",
                    "phase_index": 1,
                    "progress": {"percent": percent},
                    "display": "环境依赖构建中",
                    "render": "progress_bar",
                    "timestamp": self.get_timestamp()
                })

            # Use stdbuf to force line-buffered output, and run via /bin/bash -lc so
            # wrapper scripts (sudo/...bash) output is captured by pexpect.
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
            return False

    def _build_attack_command(self, custom_args: Optional[List[str]] = None) -> str:
        # Prefer running configured attack script
        if config.ATTACK_SCRIPT and os.path.isfile(config.ATTACK_SCRIPT):
            cmd = f"sudo -i -u gr -n bash {config.ATTACK_SCRIPT}"
            return cmd

        exp_root = config.EXPERIMENTS_ROOT
        prog_path = os.path.join(exp_root, config.ATTACK_PROG_PATH)

        if config.TASKSET_ENABLED:
            cmd = f"sudo taskset -c {config.CPU_CORE} {prog_path}"
        else:
            cmd = f"sudo {prog_path}"

        if custom_args:
            cmd += " " + " ".join(custom_args)
        else:
            cmd += ""

        return cmd

    async def stop_attack(self) -> bool:
        try:
            self.stop_requested = True
            if self.process and self.process.isalive():
                self.process.terminate(force=True)
                self.is_running = False
                await self.on_message({
                    "type": "attack_stopped",
                    "timestamp": self.get_timestamp(),
                    "message": "GhostRace attack process terminated"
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
            self.last_error = None

            await self.on_message({
                "type": "state_reset",
                "timestamp": self.get_timestamp(),
                "message": "GhostRace attack state reset"
            })
            return True
        except Exception as e:
            logger.error(f"Error resetting state: {e}")
            return False

    async def _read_process_output(self):
        parsing_results = False
        result_buffer: Dict[str, Any] = {}

        try:
            while self.is_running and self.process and self.process.isalive():
                await asyncio.sleep(0.01)
                current_time = datetime.datetime.now(datetime.timezone.utc)
                time_diff = (current_time - self.last_output_time).total_seconds()
                if time_diff > 10.0:
                    self.last_output_time = current_time
                    if self.process.isalive():
                        await self.on_message({
                            "type": "heartbeat",
                            "message": "Backend is still working. This phase may take some time...",
                            "timestamp": self.get_timestamp()
                        })

                try:
                    loop = asyncio.get_running_loop()
                    line = await loop.run_in_executor(None, self.process.readline)
                    if not line:
                        break
                    line = line.rstrip("\n")
                    if line is None:
                        continue
                    # store every raw output line
                    self.raw_output.append(line)
                    self.last_output_time = datetime.datetime.now(datetime.timezone.utc)

                    # Error detection
                    if any(err in line for err in config.LOG_PATTERNS["error_keywords"]):
                        self.last_error = line
                        await self.on_message({
                            "type": "error",
                            "message": f"Attack error: {line}",
                            "timestamp": self.get_timestamp()
                        })
                        break

                    # Note: we no longer parse RESULTS blocks — collect all output
                    # still emit some helpful realtime events below
                    if "Got signal" in line or "Speculative UAF" in line:
                        await self.on_message({
                            "type": "result_line",
                            "message": line,
                            "timestamp": self.get_timestamp()
                        })
                        # continue processing other event types

                    if line.lower().startswith("leaking") or "Leak" in line or "leak" in line:
                        await self.on_message({
                            "type": "result_line",
                            "message": line,
                            "timestamp": self.get_timestamp()
                        })
                        # continue processing other event types

                    # Phase lines
                    if line.startswith("### ") and line.endswith(" ###"):
                        phase_raw = line.replace("### ", "").replace(" ###", "")
                        normalized = phase_raw.replace(" ", "_").lower()
                        if normalized == "initialize":
                            normalized = "environment_build"
                        self.current_phase = normalized
                        self.current_phase_id = config.GHOSTRACE_PHASES.get(self.current_phase, 0)
                        await self.on_message({
                            "type": "phase_start",
                            "phase": self.current_phase,
                            "phase_name": self.current_phase,
                            "phase_id": self.current_phase_id,
                            "raw_phase": phase_raw,
                            "display": f"进入阶段: {phase_raw}",
                            "render": "plain_text",
                            "phase_index": self.current_phase_id + 1,
                            "timestamp": self.get_timestamp()
                        })
                        continue

                    # time = lines
                    if "time =" in line:
                        try:
                            time_val = float(line.split("=")[1].replace("s", "").strip())
                            if self.current_phase:
                                self.total_times[self.current_phase] = time_val
                            await self.on_message({
                                "type": "phase_complete",
                                "phase": self.current_phase,
                                "phase_name": self.current_phase,
                                "phase_id": self.current_phase_id,
                                "result": {"time_seconds": time_val},
                                "display": f"阶段完成: {self.current_phase}",
                                "render": "plain_text",
                                "phase_index": self.current_phase_id + 1,
                                "timestamp": self.get_timestamp()
                            })
                        except Exception:
                            pass
                        continue

                    # status lines
                    if line.startswith("[-] "):
                        message = line.replace("[-] ", "").strip()
                        await self.on_message({
                            "type": "status_message",
                            "message": message,
                            "timestamp": self.get_timestamp()
                        })
                        continue

                    # generic log
                    if line:
                        await self.on_message({
                            "type": "log_line",
                            "message": line,
                            "timestamp": self.get_timestamp()
                        })

                except pexpect.EOF:
                    break
                except pexpect.TIMEOUT:
                    continue

        except Exception as e:
            logger.error(f"Error reading process output: {e}")
            await self.on_message({
                "type": "error",
                "message": f"Output reading error: {str(e)}",
                "timestamp": self.get_timestamp()
            })

        finally:
            self.is_running = False
            total_time_seconds = sum(self.total_times.values()) if self.total_times else 0
            finished_at = self.get_timestamp()
            self.results = {"output": self.raw_output}
            self.last_execution_summary = {
                "status": "stopped" if not self.last_error else "error",
                "started_at": self.attack_started_at,
                "finished_at": finished_at,
                "summary": "GhostRace attack finished",
                "total_time_seconds": total_time_seconds,
                "phase_times": self.total_times,
            }

            report_success = (
                bool(self.raw_output)
                and not self.stop_requested
                and not self.last_error
                and not any("sudo:" in line.lower() for line in self.raw_output)
            )
            report_lines = [
                "# GhostRace 检测报告",
                "",
                f"- 生成时间: {finished_at}",
                f"- 是否成功: {'是' if report_success else '否'}",
                f"- 总耗时(秒): {total_time_seconds}",
                "",
                "## 分阶段耗时",
            ]
            for name, value in self.total_times.items():
                report_lines.append(f"- {name}: {value:.3f}s")
            report_lines.append("")
            report_lines.append("## 原始输出")
            if self.raw_output:
                for line in self.raw_output[:100]:
                    report_lines.append(f"- {line}")
            else:
                report_lines.append("- 无输出")

            report_content = "\n".join(report_lines)
            report_id = f"ghostrace-{int(datetime.datetime.utcnow().timestamp())}"
            report_obj = {
                "report_id": report_id,
                "module": "GhostRace_project",
                "success": report_success,
                "started_at": self.attack_started_at,
                "finished_at": finished_at,
                "summary": "GhostRace 自动生成检测报告",
                "findings": [],
                "artifacts": [{"name": "ghostrace_report.md", "format": "markdown"}],
            }
            self.last_report_summary = {
                "report_id": report_id,
                "success": report_success,
                "summary": report_obj["summary"],
                "finished_at": finished_at,
            }

            await self.on_message({
                "type": "report_file",
                "phase_index": config.GHOSTRACE_PHASES.get("report_generation", 6) + 1,
                "phase_name": "report_generation",
                "report_file": {
                    "name": "ghostrace_report.md",
                    "format": "markdown",
                    "content": report_content,
                },
                "display": "报告已生成",
                "render": "markdown",
                "timestamp": finished_at,
            })

            await self.on_message({
                "type": "attack_complete",
                "success": report_success,
                "report": report_obj,
                "total_time_seconds": total_time_seconds,
                "phase_times": self.total_times,
                "results": self.results,
                "timestamp": finished_at
            })


