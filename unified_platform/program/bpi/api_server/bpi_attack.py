"""
BPI Attack Executor and Output Parser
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

from config import config, AttackInstructionType

logger = logging.getLogger(__name__)

class BPIAttackExecutor:
    """Manages BPI attack execution and output parsing"""
    
    def __init__(self, on_message: Callable[[Dict[str, Any]], Any]):
        """
        Initialize executor
        
        Args:
            on_message: Callback function to send parsed messages (for WebSocket)
        """
        self.on_message = on_message
        self.process: Optional[pexpect.spawn] = None
        self.is_running = False
        self.total_times: Dict[str, float] = {}
        self.instruction_results: Dict[str, Dict[str, Any]] = {}
        self.current_phase: Optional[str] = None
        self.current_phase_id: int = 0
        self.last_output_time: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
        self.attack_started_at: Optional[str] = None
        self.last_execution_summary: Optional[Dict[str, Any]] = None
        self.last_report_summary: Optional[Dict[str, Any]] = None
        
    def get_timestamp(self) -> str:
        """Get current timestamp in ISO format (对齐VMScape格式)"""
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    
    async def start_attack(self, instruction_type: Optional[str] = None, 
                          custom_args: Optional[List[str]] = None) -> bool:
        """
        Start BPI attack process
        
        Args:
            instruction_type: Type of instruction to test (jump/call/ret), or None for all
            custom_args: Custom command line arguments
            
        Returns:
            True if process started successfully, False otherwise
        """
        try:
            self.is_running = True
            self.total_times = {}
            self.instruction_results = {}
            self.attack_started_at = self.get_timestamp()
            self.last_execution_summary = {
                "status": "running",
                "started_at": self.attack_started_at,
                "finished_at": None,
                "summary": "BPI attack started",
                "total_time_seconds": 0,
            }
            
            # Build command
            attack_cmd = self._build_attack_command(instruction_type, custom_args)
            print(f"Starting BPI attack with command: {attack_cmd}")
            logger.info(f"Starting BPI attack: {attack_cmd}")
            
            # 按 MODULE_INTEGRATION.md 要求，主动推送 environment_build 阶段的周期性进度
            env_phase_idx = config.BPI_PHASES.get("environment_build", 0)
            progress_points = [0, 25, 50, 75, 100]
            for pct in progress_points:
                await self.on_message({
                    "type": "phase_progress",
                    "phase_name": "environment_build",
                    "phase_index": env_phase_idx + 1,
                    "progress": {"percent": pct},
                    "display": "环境依赖构建中",
                    "render": "progress_bar",
                    "timestamp": self.get_timestamp()
                })
                # 短暂等待，模拟构建过程（可根据需要调整或配置为跳过）
                await asyncio.sleep(0.25)
            
            # Spawn process (对齐VMScape的pexpect使用)
            print("Spawning attack process...")
            self.process = pexpect.spawn(attack_cmd, encoding='utf-8', timeout=350)
            print("Attack process spawned successfully.")
            
            # Start background task for output reading
            print("BPI attack process started, beginning to read output...")
            asyncio.create_task(self._read_process_output())
            print("BPI attack execution initiated successfully.")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to start attack: {e}")
            await self.on_message({
                "type": "error",
                "message": f"Failed to start attack process: {str(e)}",
                "timestamp": self.get_timestamp()
            })
            self.is_running = False
            return False
    
    def _build_attack_command(self, instruction_type: Optional[str] = None,
                             custom_args: Optional[List[str]] = None) -> str:
        """Build the attack command with appropriate flags"""
        
        # Prefer running a wrapper script if configured and exists.
        # This allows /attack/start to run a full setup+execute script (e.g. run_bpi_poc.sh)
        if config.ATTACK_SCRIPT and os.path.isfile(config.ATTACK_SCRIPT):
            # Ensure script is executable
            # Use sudo -n to avoid hanging for password prompts when running under the API.
            cmd = f"sudo -i -u yc -n bash {config.ATTACK_SCRIPT}"
            return cmd
        
        # Fallback: run the PoC binary directly
        exp_root = config.EXPERIMENTS_ROOT
        prog_path = os.path.join(exp_root, config.ATTACK_PROG_PATH)
        
        # Basic command structure
        # Use sudo -n to avoid waiting for password prompts when running under the API
        if config.TASKSET_ENABLED:
            cmd = f"sudo taskset -c {config.CPU_CORE} {prog_path}"
        else:
            cmd = f"sudo {prog_path}"
        
        # Add custom arguments or defaults
        if custom_args:
            cmd += " " + " ".join(custom_args)
        else:
            # Default args: CPU_MSR_VALUE (usually 0 or 1)
            cmd += " 0"
        
        return cmd
    
    async def stop_attack(self) -> bool:
        """Stop the running attack process"""
        try:
            if self.process and self.process.isalive():
                self.process.terminate(force=True)
                self.is_running = False
                
                await self.on_message({
                    "type": "attack_stopped",
                    "timestamp": self.get_timestamp(),
                    "message": "BPI attack process terminated"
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
            
            await self.on_message({
                "type": "state_reset",
                "timestamp": self.get_timestamp(),
                "message": "BPI attack state reset"
            })
            return True
        except Exception as e:
            logger.error(f"Error resetting state: {e}")
            return False
    
    async def _read_process_output(self):
        """Background task to read and parse process output"""
        
        result_buffer: Dict[str, Any] = {}
        parsing_results = False
        current_instruction: Optional[str] = None
        print("Started reading attack process output...")
        try:
            while self.is_running and self.process and self.process.isalive():
                await asyncio.sleep(0.01)
                print("Checking for new output from attack process...")
                # Check for timeout
                current_time = datetime.datetime.now(datetime.timezone.utc)
                time_diff = (current_time - self.last_output_time).total_seconds()
                
                if time_diff > 10.0:
                    print("No output for 10 seconds, sending heartbeat...")
                    self.last_output_time = current_time
                    if self.process.isalive():
                        await self.on_message({
                            "type": "heartbeat",
                            "message": "Backend is still working. This phase may take some time...",
                            "timestamp": self.get_timestamp()
                        })
                
                try:
                    # Run blocking pexpect readline in a worker thread so HTTP endpoints stay responsive.
                    line = await asyncio.to_thread(self.process.readline)
                    print(f"Read line: {line.strip()}")
                    if not line:
                        break
                    
                    line = line.strip()
                    if not line:
                        continue
                    
                    self.last_output_time = datetime.datetime.now(datetime.timezone.utc)
                    logger.debug(f"Output: {line}")
                    
                    # Error detection
                    if any(err in line for err in config.LOG_PATTERNS["error_keywords"]):
                        await self.on_message({
                            "type": "error",
                            "message": f"Attack error: {line}",
                            "timestamp": self.get_timestamp()
                        })
                        break
                    
                    # Parse RESULTS section
                    if "### RESULTS START ###" in line:
                        parsing_results = True
                        result_buffer = {}
                        continue
                    
                    if "### RESULTS END ###" in line:
                        parsing_results = False
                        if result_buffer and current_instruction:
                            self.instruction_results[current_instruction] = result_buffer
                            await self.on_message({
                                "type": "instruction_results",
                                "instruction_type": current_instruction,
                                "results": result_buffer,
                                "timestamp": self.get_timestamp()
                            })
                        continue
                    
                    # Parse result lines
                    if parsing_results:
                        # Extract result key-value pairs
                        match = re.match(r"^(\S+) = (.+)$", line)
                        if match:
                            key, value = match.groups()
                            try:
                                # Try to parse as number
                                if '.' in value:
                                    result_buffer[key] = float(value)
                                else:
                                    result_buffer[key] = int(value)
                            except ValueError:
                                result_buffer[key] = value
                        
                        # Detect instruction type from results
                        if "jump_" in line or "call_" in line or "ret_" in line:
                            for instr in ["jump_", "call_", "ret_"]:
                                if instr in line:
                                    current_instruction = instr.rstrip("_")
                                    break
                        continue
                    
                    # Parse phase start (ensure environment_build first)
                    if line.startswith("### ") and line.endswith(" ###"):
                        phase_raw = line.replace("### ", "").replace(" ###", "")
                        normalized = phase_raw.replace(" ", "_").lower()
                        # Map unknown phases to training by default
                        self.current_phase = normalized
                        self.current_phase_id = config.BPI_PHASES.get(self.current_phase, 0)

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
                    
                    # Parse phase complete (time metrics)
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
                        except (ValueError, IndexError):
                            pass
                        continue
                    
                    # Parse running status lines
                    if line.startswith("[-] "):
                        message = line.replace("[-] ", "").strip()
                        await self.on_message({
                            "type": "status_message",
                            "message": message,
                            "timestamp": self.get_timestamp()
                        })
                        continue
                    
                    # Parse instruction running indicators
                    if line.startswith("[+] ") or line.startswith("[-] running"):
                        if "running jump_" in line or "jump_" in line:
                            current_instruction = "jump"
                        elif "running call_" in line or "call_" in line:
                            current_instruction = "call"
                        elif "running ret_" in line or "ret_" in line:
                            current_instruction = "ret"
                        
                        await self.on_message({
                            "type": "instruction_start",
                            "instruction_type": current_instruction,
                            "message": line,
                            "timestamp": self.get_timestamp()
                        })
                        continue
                    
                    # Generic log line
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
            finished_at = self.get_timestamp()
            total_time_seconds = sum(self.total_times.values()) if self.total_times else 0

            self.last_execution_summary = {
                "status": "stopped",
                "started_at": self.attack_started_at,
                "finished_at": finished_at,
                "summary": "BPI attack finished",
                "total_time_seconds": total_time_seconds,
                "phase_times": self.total_times,
            }

            # First send report_file event (markdown content) as required
            report_md_lines = [
                f"# BPI 检测报告",
                "",
                f"- 生成时间: {finished_at}",
                f"- 是否成功: {'是' if len(self.instruction_results) > 0 else '否'}",
                f"- 总耗时(秒): {total_time_seconds}",
                "",
                "## 分阶段耗时",
            ]
            for name, value in (self.total_times or {}).items():
                report_md_lines.append(f"- {name}: {value:.3f}s")

            report_md_lines.append("")
            report_md_lines.append("## Instruction Results")
            if self.instruction_results:
                for instr, res in self.instruction_results.items():
                    report_md_lines.append(f"### {instr}")
                    for k, v in res.items():
                        report_md_lines.append(f"- {k}: {v}")
            else:
                report_md_lines.append("- 无指令结果")

            report_content = "\n".join(report_md_lines)
            report_id = f"bpi-{int(datetime.datetime.utcnow().timestamp())}"
            report_obj = {
                "report_id": report_id,
                "module": "BPI_project",
                "success": len(self.instruction_results) > 0,
                "started_at": self.attack_started_at,
                "finished_at": finished_at,
                "summary": "自动生成检测报告",
                "findings": [],
                "artifacts": [{"name": "bpi_report.md", "format": "markdown"}],
            }

            self.last_report_summary = {
                "report_id": report_id,
                "success": len(self.instruction_results) > 0,
                "summary": report_obj["summary"],
                "finished_at": finished_at,
            }

            await self.on_message({
                "type": "report_file",
                "phase_index": config.BPI_PHASES.get("report_generation", 0) + 1,
                "phase_name": "report_generation",
                "report_file": {
                    "name": "bpi_report.md",
                    "format": "markdown",
                    "content": report_content,
                },
                "display": "报告已生成",
                "render": "markdown",
                "timestamp": self.get_timestamp(),
            })

            # Then send attack_complete with summary
            await self.on_message({
                "type": "attack_complete",
                "success": len(self.instruction_results) > 0,
                "report": report_obj,
                "total_time_seconds": total_time_seconds,
                "phase_times": self.total_times,
                "instruction_results": self.instruction_results,
                "timestamp": finished_at,
            })