#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import socket
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import aiohttp
import websockets


class Agent:
    def __init__(self, manifest_path: Path, platform_base: str, session_id: str, token: str) -> None:
        self.manifest_path = manifest_path
        self.platform_base = platform_base.rstrip("/")
        self.session_id = session_id
        self.token = token
        self.manifest = self._load_manifest()
        self.registry: Dict[str, Dict[str, Any]] = self.manifest["registry"]
        self.selected_modules = self.manifest["selected_modules"]

        self.runtime_root = manifest_path.parent / "runtime"
        self.module_venv_root = manifest_path.parent / "module_venvs"
        self.module_venv_root.mkdir(parents=True, exist_ok=True)
        self.log_root = manifest_path.parent / "logs"
        self.log_root.mkdir(parents=True, exist_ok=True)
        self.ws_url = (
            self.platform_base.replace("http://", "ws://").replace("https://", "wss://")
            + f"/ws/agent/{self.session_id}?token={self.token}"
        )

        self.http_session: Optional[aiohttp.ClientSession] = None
        self.platform_ws = None
        self.running = True

        self.processes: Dict[str, asyncio.subprocess.Process] = {}
        self.stdout_tasks: Dict[str, asyncio.Task] = {}
        self.event_tasks: Dict[str, asyncio.Task] = {}
        self.module_locks: Dict[str, asyncio.Lock] = {}
        self.module_deps_ready: Dict[str, bool] = {}
        self.module_venv_ready: Dict[str, bool] = {}
        self.module_python: Dict[str, str] = {}
        self.module_log_files: Dict[str, Path] = {}

    def _ts(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _new_run_log_file(self, module: str) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.log_root / f"{module}-{stamp}.log"
        self.module_log_files[module] = path
        with path.open("a", encoding="utf-8") as f:
            f.write(f"[{self._ts()}] run_start module={module}\n")
        return path

    def _append_module_log(self, module: str, kind: str, content: str) -> None:
        path = self.module_log_files.get(module)
        if path is None:
            path = self.log_root / f"{module}-latest.log"
            self.module_log_files[module] = path
        with path.open("a", encoding="utf-8") as f:
            f.write(f"[{self._ts()}] {kind}: {content}\n")

    def _load_manifest(self) -> Dict[str, Any]:
        with self.manifest_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    async def _emit(self, payload: Dict[str, Any]) -> None:
        if self.platform_ws is None:
            return
        try:
            await self.platform_ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            pass

    async def _emit_log(self, level: str, message: str, module: Optional[str] = None) -> None:
        payload: Dict[str, Any] = {
            "type": "agent_log",
            "level": level,
            "message": message,
        }
        if module:
            payload["module"] = module
        await self._emit(payload)

    async def _read_module_stdout(self, module: str, proc: asyncio.subprocess.Process) -> None:
        if proc.stdout is None:
            return
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            text = line.decode(errors="ignore").rstrip()
            if text:
                self._append_module_log(module, "process_output", text)
                await self._emit(
                    {
                        "type": "module_event",
                        "module": module,
                        "payload": {
                            "type": "process_output",
                            "line": text,
                        },
                    }
                )

    async def _bridge_module_ws(self, module: str, ws_url: str) -> None:
        while self.running:
            proc = self.processes.get(module)
            if proc is None or proc.returncode is not None:
                return
            try:
                async with websockets.connect(ws_url, ping_interval=20) as ws:
                    await self._emit_log("info", f"Connected module event stream: {ws_url}", module)
                    while True:
                        raw = await ws.recv()
                        if isinstance(raw, bytes):
                            raw = raw.decode(errors="ignore")
                        try:
                            payload = json.loads(raw)
                        except Exception:
                            payload = {"type": "raw", "data": raw}
                        self._append_module_log(module, "module_event", json.dumps(payload, ensure_ascii=False))
                        await self._emit(
                            {
                                "type": "module_event",
                                "module": module,
                                "payload": payload,
                            }
                        )
            except asyncio.CancelledError:
                return
            except Exception as e:
                await self._emit_log("warning", f"Event stream reconnect: {e}", module)
                await asyncio.sleep(2)

    async def _http_request(
        self,
        method: str,
        url: str,
        payload_mode: str,
        payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if self.http_session is None:
            raise RuntimeError("HTTP session not initialized")

        kwargs: Dict[str, Any] = {}
        if payload_mode == "json":
            kwargs["json"] = payload or {}
        elif payload_mode == "query":
            kwargs["params"] = payload or {}

        async with self.http_session.request(method, url, **kwargs) as resp:
            text = await resp.text()
            try:
                data = json.loads(text)
            except Exception:
                data = {"raw": text}
            return {"status": resp.status, "body": data}

    async def _wait_http_ready(self, module: str, timeout_sec: int = 30) -> bool:
        cfg = self.registry[module]
        base = cfg["local_api_base"]
        end = asyncio.get_running_loop().time() + timeout_sec

        while asyncio.get_running_loop().time() < end:
            try:
                result = await self._http_request("GET", base + "/attack/status", "none", None)
                if result["status"] < 500:
                    return True
            except Exception:
                pass
            await asyncio.sleep(1)
        return False

    def _find_requirements_files(self, module: str) -> list[Path]:
        cfg = self.registry[module]
        source_dir = cfg.get("source_dir", "")
        workdir = cfg.get("workdir", source_dir)

        candidates = [
            self.runtime_root / source_dir / "requirements.txt",
            self.runtime_root / workdir / "requirements.txt",
            self.runtime_root / source_dir / "api_server" / "requirements.txt",
            self.runtime_root / source_dir / "backend" / "requirements.txt",
        ]

        seen = set()
        results: list[Path] = []
        for path in candidates:
            key = str(path.resolve()) if path.exists() else str(path)
            if key in seen:
                continue
            seen.add(key)
            if path.exists() and path.is_file():
                results.append(path)
        return results

    async def _run_cmd_stream(self, module: str, cmd: list[str], cwd: Path, env: Dict[str, str]) -> int:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(cwd),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        if proc.stdout is not None:
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors="ignore").rstrip()
                if text:
                    self._append_module_log(module, "dependency_output", text)
                    await self._emit(
                        {
                            "type": "module_event",
                            "module": module,
                            "payload": {
                                "type": "dependency_output",
                                "line": text,
                            },
                        }
                    )
        return await proc.wait()

    def _module_venv_python_path(self, module: str) -> Path:
        venv_dir = self.module_venv_root / module
        if os.name == "nt":
            return venv_dir / "Scripts" / "python.exe"
        return venv_dir / "bin" / "python"

    async def _ensure_module_venv(self, module: str, env: Dict[str, str]) -> str:
        if self.module_venv_ready.get(module):
            return self.module_python[module]

        py_path = self._module_venv_python_path(module)
        if not py_path.exists():
            await self._emit(
                {
                    "type": "module_status",
                    "module": module,
                    "status": "venv_creating",
                    "venv_path": str(py_path.parent.parent),
                }
            )
            code = await self._run_cmd_stream(
                module,
                [sys.executable, "-m", "venv", str(py_path.parent.parent)],
                cwd=self.runtime_root,
                env=env,
            )
            if code != 0:
                raise RuntimeError(f"Failed to create module venv for {module}")

        code = await self._run_cmd_stream(
            module,
            [str(py_path), "-m", "pip", "install", "--upgrade", "pip"],
            cwd=self.runtime_root,
            env=env,
        )
        if code != 0:
            raise RuntimeError(f"Failed to upgrade pip in module venv for {module}")

        self.module_venv_ready[module] = True
        self.module_python[module] = str(py_path)
        await self._emit(
            {
                "type": "module_status",
                "module": module,
                "status": "venv_ready",
                "venv_python": str(py_path),
            }
        )
        return str(py_path)

    async def _ensure_module_dependencies(self, module: str, env: Dict[str, str], module_python: str) -> None:
        if self.module_deps_ready.get(module):
            return

        req_files = self._find_requirements_files(module)
        if not req_files:
            self.module_deps_ready[module] = True
            return

        await self._emit(
            {
                "type": "module_status",
                "module": module,
                "status": "dependencies_installing",
                "requirements": [str(p) for p in req_files],
            }
        )

        for req in req_files:
            await self._emit_log("info", f"Installing dependencies from {req}", module)
            code = await self._run_cmd_stream(
                module,
                [module_python, "-m", "pip", "install", "-r", str(req)],
                cwd=self.runtime_root,
                env=env,
            )
            if code != 0:
                await self._emit(
                    {
                        "type": "module_status",
                        "module": module,
                        "status": "dependencies_failed",
                        "requirements_file": str(req),
                        "exit_code": code,
                    }
                )
                raise RuntimeError(f"Dependency installation failed for {module}: {req}")

        self.module_deps_ready[module] = True
        await self._emit(
            {
                "type": "module_status",
                "module": module,
                "status": "dependencies_ready",
            }
        )

    async def _prepare_module_runtime(self, module: str) -> None:
        cfg = self.registry[module]
        source_dir = cfg.get("source_dir", "")
        base = self.runtime_root / source_dir
        prepare_cfg = cfg.get("prepare", {})
        patterns = prepare_cfg.get("chmod_exec_globs", [])
        if not patterns:
            return

        changed: list[str] = []
        for pattern in patterns:
            for path in base.glob(pattern):
                if not path.exists() or not path.is_file():
                    continue
                mode = path.stat().st_mode
                new_mode = mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
                if new_mode != mode:
                    os.chmod(path, new_mode)
                    changed.append(str(path))

        await self._emit(
            {
                "type": "module_status",
                "module": module,
                "status": "runtime_prepared",
                "chmod_exec_count": len(changed),
            }
        )

    async def _start_backend(self, module: str) -> None:
        cfg = self.registry[module]
        proc = self.processes.get(module)
        if proc and proc.returncode is None:
            return
        log_file = self._new_run_log_file(module)

        cmd = list(cfg["start_command"])
        workdir = self.runtime_root / cfg["workdir"]
        cfg_env = cfg.get("env", {})
        env = os.environ.copy()
        env.update(cfg_env)
        module_python = await self._ensure_module_venv(module, env)

        if cmd and cmd[0] == "python3":
            cmd[0] = module_python

        await self._prepare_module_runtime(module)
        await self._ensure_module_dependencies(module, env, module_python)
        await self._emit_log("info", f"Starting backend: {' '.join(cmd)}", module)
        self._append_module_log(module, "backend_start_cmd", " ".join(cmd))

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(workdir),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self.processes[module] = proc
        self.stdout_tasks[module] = asyncio.create_task(self._read_module_stdout(module, proc))

        ready = await self._wait_http_ready(module)
        proc_exited = proc.returncode is not None
        startup_ok = bool(ready and not proc_exited)
        await self._emit(
            {
                "type": "module_status",
                "module": module,
                "status": "backend_ready" if startup_ok else "backend_not_ready",
                "pid": proc.pid,
                "exit_code": proc.returncode,
                "log_file": str(log_file),
            }
        )

        if not startup_ok:
            if proc_exited:
                raise RuntimeError(
                    f"Backend process exited during startup (pid={proc.pid}, exit_code={proc.returncode}). "
                    "This usually means port conflict or startup failure."
                )
            raise RuntimeError("Backend not reachable after startup timeout")

        event_cfg = cfg.get("event_stream", {})
        if event_cfg.get("type") == "websocket_json":
            task = self.event_tasks.get(module)
            if task and not task.done():
                task.cancel()
            self.event_tasks[module] = asyncio.create_task(self._bridge_module_ws(module, event_cfg["url"]))

    async def _stop_backend(self, module: str) -> None:
        proc = self.processes.get(module)
        if not proc or proc.returncode is not None:
            return

        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()

        event_task = self.event_tasks.get(module)
        if event_task and not event_task.done():
            event_task.cancel()

        self._append_module_log(module, "backend_stopped", f"pid={proc.pid}")
        await self._emit({"type": "module_status", "module": module, "status": "backend_stopped"})

    async def _run_control(self, module: str, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        cfg = self.registry[module]
        ctrl = cfg.get("control", {}).get(action)
        if not ctrl:
            return {"ok": False, "error": f"Control '{action}' not defined"}

        ctrl_type = ctrl.get("type")
        if ctrl_type != "http":
            return {"ok": False, "error": f"Unsupported control type: {ctrl_type}, only http is allowed"}
        method = ctrl.get("method", "POST")
        path = ctrl["path"]
        payload_mode = ctrl.get("payload_mode", "none")
        default_payload = ctrl.get("default_payload", {})
        payload = dict(default_payload)
        payload.update(params or {})
        if payload_mode == "none":
            payload = {}
        url = cfg["local_api_base"] + path
        result = await self._http_request(method, url, payload_mode, payload)
        return {"ok": result["status"] < 400, "result": result}

    async def handle_command(self, command: Dict[str, Any]) -> None:
        module = command.get("module")
        action = command.get("action")
        params = command.get("params", {})

        if module not in self.registry:
            await self._emit({"type": "agent_error", "message": f"Unknown module: {module}"})
            return

        lock = self.module_locks.setdefault(module, asyncio.Lock())
        async with lock:
            try:
                if action == "start":
                    await self._start_backend(module)
                    result = await self._run_control(module, "start", params)
                    self._append_module_log(module, "command_result", json.dumps({"action": "start", "result": result}, ensure_ascii=False))
                    await self._emit({"type": "module_result", "module": module, "action": "start", "result": result})

                elif action == "stop":
                    result = await self._run_control(module, "stop", params)
                    await self._stop_backend(module)
                    self._append_module_log(module, "command_result", json.dumps({"action": "stop", "result": result}, ensure_ascii=False))
                    await self._emit({"type": "module_result", "module": module, "action": "stop", "result": result})

                elif action == "reset":
                    result = await self._run_control(module, "reset", params)
                    self._append_module_log(module, "command_result", json.dumps({"action": "reset", "result": result}, ensure_ascii=False))
                    await self._emit({"type": "module_result", "module": module, "action": "reset", "result": result})

                elif action == "status":
                    proc = self.processes.get(module)
                    process_running = bool(proc and proc.returncode is None)
                    api_base = self.registry[module]["local_api_base"]
                    try:
                        control_result = await self._run_control(module, "status", params)
                        await self._emit(
                            {
                                "type": "module_result",
                                "module": module,
                                "action": "status",
                                "result": {
                                    "ok": control_result.get("ok", False),
                                    "process_running": process_running,
                                    "api_base": api_base,
                                    "api": control_result.get("result"),
                                },
                            }
                        )
                        self._append_module_log(
                            module,
                            "command_result",
                            json.dumps({"action": "status", "ok": control_result.get("ok", False), "api": control_result.get("result")}, ensure_ascii=False),
                        )
                    except Exception as e:
                        await self._emit(
                            {
                                "type": "module_result",
                                "module": module,
                                "action": "status",
                                "result": {
                                    "ok": False,
                                    "process_running": process_running,
                                    "api_base": api_base,
                                    "error": str(e),
                                },
                            }
                        )
                        self._append_module_log(
                            module,
                            "command_result",
                            json.dumps({"action": "status", "ok": False, "error": str(e)}, ensure_ascii=False),
                        )

                else:
                    await self._emit(
                        {
                            "type": "agent_error",
                            "module": module,
                            "message": f"Unsupported action: {action}",
                        }
                    )
            except Exception as e:
                await self._emit({"type": "agent_error", "module": module, "message": str(e)})

    async def _heartbeat(self) -> None:
        while self.running:
            await self._emit(
                {
                    "type": "agent_heartbeat",
                    "host": socket.gethostname(),
                    "selected_modules": self.selected_modules,
                }
            )
            await asyncio.sleep(15)

    async def _auto_start_if_needed(self) -> None:
        if not self.manifest.get("auto_start"):
            return
        for module in self.selected_modules:
            await self.handle_command({"module": module, "action": "start", "params": {}})
            await asyncio.sleep(1)

    async def run(self) -> None:
        self.http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))
        heartbeat_task = asyncio.create_task(self._heartbeat())

        try:
            while self.running:
                try:
                    async with websockets.connect(self.ws_url, ping_interval=20) as ws:
                        self.platform_ws = ws

                        await self._emit(
                            {
                                "type": "agent_ready",
                                "host": socket.gethostname(),
                                "python": sys.version,
                                "selected_modules": self.selected_modules,
                            }
                        )

                        await self._auto_start_if_needed()

                        while True:
                            raw = await ws.recv()
                            if isinstance(raw, bytes):
                                raw = raw.decode(errors="ignore")
                            try:
                                msg = json.loads(raw)
                            except Exception:
                                continue
                            if msg.get("type") == "command":
                                await self.handle_command(msg)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    print(f"[agent] reconnect in 3s: {e}")
                    await asyncio.sleep(3)
                finally:
                    self.platform_ws = None
        finally:
            heartbeat_task.cancel()
            for module in list(self.processes.keys()):
                try:
                    await self._stop_backend(module)
                except Exception:
                    pass
            if self.http_session:
                await self.http_session.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="POC/EXP reverse-connect runner agent")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--platform-base", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--token", required=True)
    return parser.parse_args()


async def amain() -> None:
    args = parse_args()
    agent = Agent(
        manifest_path=Path(args.manifest).resolve(),
        platform_base=args.platform_base,
        session_id=args.session_id,
        token=args.token,
    )
    await agent.run()


if __name__ == "__main__":
    asyncio.run(amain())
