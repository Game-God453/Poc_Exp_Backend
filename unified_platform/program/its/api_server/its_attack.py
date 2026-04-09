"""
ITS Attack Executor and Output Parser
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
import re
import signal
from typing import Optional, Dict, List, Callable, Any

from config import config, AttackInstructionType

logger = logging.getLogger(__name__)

class ITSAttackExecutor:
    """Manages ITS attack execution and output parsing"""
    
    def __init__(self, on_message: Callable[[Dict[str, Any]], Any]):
        """
        Initialize executor
        
        Args:
            on_message: Callback function to send parsed messages (for WebSocket)
        """
        self.on_message = on_message
        self.process: Optional[pexpect.spawn] = None
        self.is_running = False
        self.stop_reason: Optional[str] = None
        self.total_times: Dict[str, float] = {}
        self.instruction_results: Dict[str, Dict[str, Any]] = {}
        self.current_phase: Optional[str] = None
        self.current_phase_id: int = 0
        self.current_phase_started_at: Optional[str] = None
        self.last_output_time: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
        self.secret_data: Optional[str] = None
        self.output_lines: List[str] = []
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.last_error: Optional[str] = None
        self.last_execution_summary: Optional[Dict[str, Any]] = None
        self.last_report_summary: Optional[Dict[str, Any]] = None
        self.last_report_markdown: Optional[str] = None
        self.progress_task: Optional[asyncio.Task] = None
        self.timeout_task: Optional[asyncio.Task] = None
        self._finalized: bool = False
        
        # 超时控制
        self.total_timeout_seconds = config.TOTAL_TIMEOUT
        
    def get_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        return datetime.datetime.now(datetime.timezone.utc).isoformat() + "Z"

    def _phase_index_for(self, phase_name: Optional[str]) -> int:
        phase_map = {
            "environment_build": 1,
            "attack_preparation": 2,
            "poc_execution": 3,
            "report_generation": 4,
        }
        return phase_map.get(phase_name or "", 0)

    def _phase_display(self, phase_name: str) -> str:
        return {
            "environment_build": "环境依赖构建中",
            "attack_preparation": "攻击准备中",
            "poc_execution": "PoC 执行中",
            "report_generation": "报告生成中",
        }.get(phase_name, phase_name)

    def _phase_render(self, phase_name: str) -> str:
        return {
            "environment_build": "progress_bar",
            "attack_preparation": "animation",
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
        for percent in [5, 18, 34, 49, 66, 82, 95]:
            if not self.is_running or self.current_phase != "environment_build":
                break
            await self._emit_phase_event(
                "phase_progress",
                "environment_build",
                progress={"percent": percent},
                display="环境依赖构建中",
                render="progress_bar",
            )
            await asyncio.sleep(2)

    def _build_execution_summary(self, success: bool) -> Dict[str, Any]:
        total_time_seconds = sum(self.total_times.values()) if self.total_times else 0
        summary_text = "ITS PoC 执行完成"
        if self.stop_reason == "timeout":
            summary_text = f"ITS PoC 已在 {self.total_timeout_seconds} 秒后自动停止"
        elif self.stop_reason == "user":
            summary_text = "ITS PoC 已停止"
        elif self.last_error:
            summary_text = f"ITS PoC 执行失败: {self.last_error}"

        findings: List[Dict[str, Any]] = []
        if self.total_times:
            findings.append({"type": "phase_times", "data": self.total_times})
        if self.secret_data:
            findings.append({"type": "secret", "data": self.secret_data})
        if self.output_lines:
            findings.append({"type": "output_lines", "count": len(self.output_lines)})

        artifacts = [
            {"name": "its_report.md", "format": "markdown"},
            {"name": "its_output.log", "format": "text"},
        ]

        return {
            "status": "success" if success else ("error" if self.last_error else "stopped"),
            "summary": summary_text,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total_time_seconds": total_time_seconds,
            "phase_times": self.total_times,
            "command": getattr(self, "last_command", None),
            "findings": findings,
            "artifacts": artifacts,
            "success": success,
        }

    def _build_report_markdown(self, summary: Dict[str, Any]) -> str:
        preview_lines = self.output_lines[-200:] if self.output_lines else ["No process output captured."]
        phase_lines = ["- 无可用阶段耗时"]
        if self.total_times:
            phase_lines = [f"- {name}: {value:.3f}s" for name, value in self.total_times.items()]

        report_lines = [
            "# ITS 检测报告",
            "",
            f"- 模块: ITS_project",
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
            *preview_lines,
            "```",
        ]
        return "\n".join(report_lines)

    async def _finalize_run(self) -> None:
        if self._finalized:
            return
        self._finalized = True

        self.is_running = False
        self.finished_at = self.get_timestamp()
        if self.timeout_task and not self.timeout_task.done():
            self.timeout_task.cancel()
        if self.progress_task and not self.progress_task.done():
            self.progress_task.cancel()

        success = bool(self.output_lines) and self.stop_reason not in {"timeout", "user"} and not self.last_error
        summary = self._build_execution_summary(success)
        report_markdown = self._build_report_markdown(summary)
        report_obj = {
            "report_id": str(uuid.uuid4()),
            "module": "ITS_project",
            "success": success,
            "started_at": summary["started_at"],
            "finished_at": summary["finished_at"],
            "summary": summary["summary"],
            "findings": summary["findings"],
            "artifacts": summary["artifacts"],
        }

        self.last_execution_summary = summary
        self.last_report_summary = report_obj
        self.last_report_markdown = report_markdown

        # 在 finalize 中统一发送 instruction_results（如果有），确保它在 report_file/attack_complete 之前。
        if self.instruction_results:
            try:
                await self.on_message({
                    "type": "instruction_results",
                    "instruction_type": "its_attack",
                    "results": self.instruction_results.get("its_attack"),
                    "timestamp": self.get_timestamp()
                })
            except Exception:
                logger.exception("Failed to send instruction_results during finalize")

        await self.on_message({
            "type": "phase_start",
            "phase_name": "report_generation",
            "phase_index": 4,
            "display": "报告生成中",
            "render": "markdown",
            "timestamp": self.get_timestamp(),
        })
        await self.on_message({
            "type": "report_file",
            "phase_index": 4,
            "phase_name": "report_generation",
            "display": "报告已生成",
            "render": "markdown",
            "report_file": {
                "name": "its_report.md",
                "format": "markdown",
                "content": report_markdown,
            },
            "timestamp": self.get_timestamp(),
        })
        await self.on_message({
            "type": "attack_complete",
            "success": success,
            "report": report_obj,
            "timestamp": self.get_timestamp(),
        })
    
    async def start_attack(self, instruction_type: Optional[str] = None, 
                          custom_args: Optional[List[str]] = None) -> bool:
        """
        Start ITS attack process
        
        Args:
            instruction_type: Target attack type (leak_dummy/leak_shadow or None for default)
            custom_args: Custom command line arguments
            
        Returns:
            True if process started successfully, False otherwise
        """
        try:
            self._finalized = False
            self.stop_reason = None
            self.last_error = None
            self.started_at = self.get_timestamp()
            self.finished_at = None
            self.last_execution_summary = None
            self.last_report_summary = None
            self.last_report_markdown = None
            self.is_running = True
            self.total_times = {}
            self.instruction_results = {}
            self.secret_data = None
            self.output_lines = []
            self.current_phase = "environment_build"
            self.current_phase_id = self._phase_index_for(self.current_phase)
            self.current_phase_started_at = self.started_at
            
            # Build command
            attack_cmd = self._build_attack_command(instruction_type, custom_args)
            # 保存命令以便外部查询/返回
            self.last_command = attack_cmd
            print(f"Starting ITS attack with command: {attack_cmd}")
            logger.info(f"Starting ITS attack: {attack_cmd}")
            
            # 广播攻击启动信息和初始化进度
            await self.on_message({
                "type": "attack_start",
                "command": attack_cmd,
                "timestamp": self.get_timestamp(),
                "message": "ITS attack process initiated"
            })

            await self._emit_phase_event(
                "phase_start",
                "environment_build",
                progress={"percent": 5},
                display="环境依赖构建中",
                render="progress_bar",
            )
            self.progress_task = asyncio.create_task(self._emit_environment_progress())
            
            # Spawn process
            print("Spawning attack process...")
            self.process = pexpect.spawn(attack_cmd, encoding='utf-8', timeout=300, maxread=20000)
            print("Attack process spawned successfully.")
            
            # 设置总超时任务
            self.timeout_task = asyncio.create_task(self._monitor_timeout())
            
            # Start background task for output reading
            print("ITS attack process started, beginning to read output...")
            asyncio.create_task(self._read_process_output())
            print("ITS attack execution initiated successfully.")
            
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
            if self.progress_task and not self.progress_task.done():
                self.progress_task.cancel()
            return False
    
    def _build_attack_command(self, instruction_type: Optional[str] = None,
                             custom_args: Optional[List[str]] = None) -> str:
        """Build the attack command with appropriate flags"""
        # 如果指定了 RUN_SCRIPT（例如自定义脚本路径），优先使用它
        if os.path.isfile(config.RUN_SCRIPT):
            cmd = f"bash {shlex.quote(config.RUN_SCRIPT)}"
            if instruction_type:
                cmd += f" {shlex.quote(instruction_type)}"
            if custom_args:
                cmd += " " + " ".join(shlex.quote(str(arg)) for arg in custom_args)
            return cmd

        # 默认在 ITS_ROOT/pocs/its-exploit 目录下执行 run.sh，并设置 ARCH 环境变量
        exp_root = config.ITS_ROOT
        run_dir = os.path.join(exp_root, "pocs", "its-exploit")
        run_script = os.path.join(run_dir, "run.sh")

        attack_type = instruction_type or "leak_dummy"

        # 将 config.PROCESSOR_ARCH 转为类似 INTEL_11_GEN 的大写格式
        arch_env = config.PROCESSOR_ARCH.value.upper()

        # 在目标目录执行命令，确保使用 PoC 要求的调用形式
        cmd = f"cd {shlex.quote(run_dir)} && ARCH={arch_env} bash {shlex.quote(run_script)} -p {shlex.quote(attack_type)}"
        if custom_args:
            cmd += " " + " ".join(shlex.quote(str(arg)) for arg in custom_args)
        return cmd
    
    async def stop_attack(self) -> bool:
        """Stop the running attack process"""
        try:
            self.stop_reason = self.stop_reason or "user"
            if self.process and self.process.isalive():
                self.process.terminate(force=True)
                self.is_running = False
                
                # 取消超时任务
                if self.timeout_task and not self.timeout_task.done():
                    self.timeout_task.cancel()
                if self.progress_task and not self.progress_task.done():
                    self.progress_task.cancel()
                
                await self.on_message({
                    "type": "attack_stopped",
                    "timestamp": self.get_timestamp(),
                    "message": "ITS attack process terminated"
                })
                return True
        except Exception as e:
            logger.error(f"Error stopping attack: {e}")
        return False
    
    async def reset_state(self) -> bool:
        """Reset attack state for next run"""
        try:
            await self.stop_attack()
            self.total_times = {}
            self.instruction_results = {}
            self.current_phase = None
            self.current_phase_id = 0
            self.secret_data = None
            self.output_lines = []
            self.started_at = None
            self.finished_at = None
            self.last_error = None
            self.last_execution_summary = None
            self.last_report_summary = None
            self.last_report_markdown = None
            self.stop_reason = None
            self._finalized = False
            
            await self.on_message({
                "type": "state_reset",
                "timestamp": self.get_timestamp(),
                "message": "ITS attack state reset"
            })
            return True
        except Exception as e:
            logger.error(f"Error resetting state: {e}")
            return False
    
    async def _monitor_timeout(self):
        """Monitor total execution time and force stop if exceeded"""
        try:
            logger.info(f"Timeout monitor started for {self.total_timeout_seconds}s")
            await asyncio.sleep(self.total_timeout_seconds)
            logger.info("Timeout monitor woke up")
            if self.is_running and self.process and self.process.isalive():
                logger.warning(f"Attack exceeded total timeout {self.total_timeout_seconds}s, forcing stop")
                self.stop_reason = "timeout"
                await self.on_message({
                    "type": "error",
                    "message": f"Attack timed out after {self.total_timeout_seconds}s, force stopping.",
                    "timestamp": self.get_timestamp()
                })
                # Try to stop the process; then ensure finalization happens even if output reader
                # doesn't reach its finally block (e.g., blocked read). Calling _finalize_run
                # here guarantees 'attack_complete' is emitted.
                try:
                    await self.stop_attack()
                except Exception:
                    logger.exception("Error while stopping attack after timeout")
                try:
                    await self._finalize_run()
                except Exception:
                    logger.exception("Error while finalizing run after timeout")
        except asyncio.CancelledError:
            pass
    
    async def _read_process_output(self):
        """Background task to read and parse process output"""
        result_buffer: Dict[str, Any] = {}
        parsing_results = False

        print("Started reading attack process output...")
        try:
            while self.is_running and self.process and self.process.isalive():
                await asyncio.sleep(0.01)
                try:
                    loop = asyncio.get_running_loop()
                    line = await loop.run_in_executor(None, self.process.readline)
                    
                    if not line:
                        if not self.process.isalive():
                            break
                        continue

                    line = line.rstrip('\n')
                    print(line)
                    if not line:
                        continue

                    # 保存原始输出行（用于返回 raw_output）
                    self.output_lines.append(line)

                    # 更新最后输出时间
                    self.last_output_time = datetime.datetime.now(datetime.timezone.utc)
                    logger.debug(f"Output: {line}")

                    if line.startswith("### ") and line.endswith(" ###"):
                        raw_phase = line.replace("### ", "").replace(" ###", "").strip()
                        phase_name = raw_phase.replace(" ", "_").lower()
                        self.current_phase = phase_name
                        self.current_phase_id = self._phase_index_for(phase_name)
                        self.current_phase_started_at = self.get_timestamp()
                        await self._emit_phase_event("phase_start", phase_name, raw_phase=raw_phase)
                        continue

                    if line == "Leaking a dummy secret" or line.startswith("================== ENVIRONMENT INFO"):
                        if self.current_phase != "poc_execution":
                            self.current_phase = "poc_execution"
                            self.current_phase_id = self._phase_index_for(self.current_phase)
                            self.current_phase_started_at = self.get_timestamp()
                            await self._emit_phase_event("phase_start", "poc_execution", display="PoC 执行中", render="animation")
                        # fall through to normal logging

                    # 错误检测
                    if any(err in line for err in config.LOG_PATTERNS["error_keywords"]):
                        self.last_error = line
                        await self.on_message({
                            "type": "error",
                            "message": f"Attack error: {line}",
                            "timestamp": self.get_timestamp()
                        })

                    # 尝试简单发现 secret（如果存在明确行）
                    secret_match = re.match(config.LOG_PATTERNS.get("secret_line", r"^Secret: (.*)$"), line)
                    if secret_match:
                        self.secret_data = secret_match.group(1)
                        await self.on_message({
                            "type": "status_message",
                            "message": "Secret detected in output",
                            "timestamp": self.get_timestamp()
                        })

                    # 发送通用日志行事件，便于前端实时显示
                    await self.on_message({
                        "type": "log_line",
                        "message": line,
                        "timestamp": self.get_timestamp()
                    })

                except pexpect.EOF:
                    break
                except pexpect.TIMEOUT:
                    current_time = datetime.datetime.now(datetime.timezone.utc)
                    if (current_time - self.last_output_time).total_seconds() > 10.0:
                        self.last_output_time = current_time
                        await self.on_message({
                            "type": "heartbeat",
                            "message": "Backend is still working. This phase may take some time...",
                            "timestamp": self.get_timestamp()
                        })
                    continue

        except Exception as e:
            logger.error(f"Error reading process output: {e}")
            await self.on_message({
                "type": "error",
                "message": f"Output reading error: {str(e)}",
                "timestamp": self.get_timestamp()
            })

        finally:
            # 汇总原始输出，限制大小
            raw_output = "\n".join(self.output_lines)
            raw_output_preview = raw_output
            MAX_PREVIEW = 20000
            if len(raw_output_preview) > MAX_PREVIEW:
                raw_output_preview = raw_output_preview[-MAX_PREVIEW:]

            its_result = {
                "raw_output_preview": raw_output_preview,
            }
            if self.secret_data:
                its_result["secret"] = self.secret_data

            self.instruction_results["its_attack"] = its_result

            # 委托给 _finalize_run() 统一发送所有后续事件（包括 instruction_results、report_file、attack_complete）。
            # 如果已经 finalized，则 _finalize_run() 会快速返回，因此不会重复发送。
            await self._finalize_run()
    
    def _map_phase(self, raw_phase: str) -> str:
        """Map raw phase string to internal phase name"""
        raw_lower = raw_phase.lower()
        if "kaslr" in raw_lower or "prefetch" in raw_lower:
            return "kaslr_break"
        elif "cbpf" in raw_lower or "massaging" in raw_lower or "memory" in raw_lower:
            return "cbpf_massaging"
        elif "collision" in raw_lower or "branch" in raw_lower:
            return "branch_collision"
        elif "sidechannel" in raw_lower or "flush" in raw_lower or "reload" in raw_lower:
            return "sidechannel_leak"
        elif "result" in raw_lower or "secret" in raw_lower:
            return "result"
        else:
            return raw_lower.replace(" ", "_")
