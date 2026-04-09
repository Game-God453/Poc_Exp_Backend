#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.request
import venv
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import websockets
except Exception:  # pragma: no cover
    websockets = None


ROOT = Path(__file__).resolve().parents[1]
PROGRAM_DIR = ROOT / "program"
REPORT_DIR = ROOT / "selftest_reports"
VENV_DIR = ROOT / ".selftest_venvs"
REQ_CANDIDATES = ["requirements.txt", "api_server/requirements.txt", "backend/requirements.txt"]


@dataclass
class ModuleCandidate:
    source_dir: str
    root: Path
    api_doc: Path
    module_spec: Path
    one_click: Path
    requirements: Path
    backend_workdir: Path
    backend_entry: str
    issues: List[str]


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def find_requirements(module_root: Path) -> Optional[Path]:
    for rel in REQ_CANDIDATES:
        p = module_root / rel
        if p.exists():
            return p
    return None


def find_backend(module_root: Path) -> Optional[Tuple[Path, str]]:
    for rel in ("api_server/main.py", "backend/main.py", "main.py"):
        p = module_root / rel
        if p.exists():
            return p.parent, "main:app"
    return None


def validate_module_structure(module_root: Path) -> ModuleCandidate:
    api_doc = module_root / "API.md"
    module_spec = module_root / "module_spec.json"
    one_click = module_root / "scripts" / "one_click_start.sh"
    req = find_requirements(module_root)
    backend = find_backend(module_root)
    issues: List[str] = []

    if not api_doc.exists():
        issues.append("missing API.md")
    if not module_spec.exists():
        issues.append("missing module_spec.json")
    if not one_click.exists():
        issues.append("missing scripts/one_click_start.sh")
    if req is None:
        issues.append("missing requirements.txt / api_server/requirements.txt / backend/requirements.txt")
    if backend is None:
        issues.append("missing backend entry (api_server/main.py or backend/main.py or main.py)")

    if module_spec.exists():
        try:
            spec = read_json(module_spec)
            phase_count = spec.get("phase_count")
            if not isinstance(phase_count, int) or phase_count <= 2:
                issues.append("module_spec.phase_count must be integer > 2")
            eta = spec.get("estimated_runtime_seconds")
            if not isinstance(eta, dict) or "min" not in eta or "max" not in eta:
                issues.append("module_spec.estimated_runtime_seconds must include min/max")
            platforms = spec.get("platforms")
            if not isinstance(platforms, list) or not platforms:
                issues.append("module_spec.platforms must be non-empty array")
            elif not all(str(x).lower() in {"linux", "windows"} for x in platforms):
                issues.append("module_spec.platforms only supports linux/windows")
            ev = spec.get("event_stream")
            if not isinstance(ev, dict):
                issues.append("module_spec.event_stream must be object")
            else:
                if ev.get("path") != "/attack":
                    issues.append("module_spec.event_stream.path must be /attack")
                if str(ev.get("protocol", "")).lower() != "websocket":
                    issues.append("module_spec.event_stream.protocol must be websocket")
        except Exception as exc:
            issues.append(f"invalid module_spec.json: {exc}")

    backend_workdir = backend[0] if backend else module_root
    backend_entry = backend[1] if backend else "main:app"
    return ModuleCandidate(
        source_dir=module_root.name,
        root=module_root,
        api_doc=api_doc,
        module_spec=module_spec,
        one_click=one_click,
        requirements=req if req else module_root / "requirements.txt",
        backend_workdir=backend_workdir,
        backend_entry=backend_entry,
        issues=issues,
    )


def discover_modules() -> Tuple[List[ModuleCandidate], List[ModuleCandidate]]:
    ok: List[ModuleCandidate] = []
    bad: List[ModuleCandidate] = []
    for module_root in sorted([p for p in PROGRAM_DIR.iterdir() if p.is_dir()], key=lambda p: p.name.lower()):
        c = validate_module_structure(module_root)
        if c.issues:
            bad.append(c)
        else:
            ok.append(c)
    return ok, bad


def pick_module(candidates: List[ModuleCandidate], direct_name: Optional[str]) -> ModuleCandidate:
    if direct_name:
        for c in candidates:
            if c.source_dir == direct_name:
                return c
        raise SystemExit(f"module not found or not selftest-ready: {direct_name}")

    print("\nSelftest-ready modules:\n")
    for idx, c in enumerate(candidates, start=1):
        print(f"{idx:2d}. {c.source_dir}")
    print("")

    while True:
        raw = input("Choose module index for selftest: ").strip()
        if not raw.isdigit():
            print("Please input a number.")
            continue
        i = int(raw)
        if 1 <= i <= len(candidates):
            return candidates[i - 1]
        print("Index out of range.")


def ensure_venv(module_name: str, requirements: Path) -> Path:
    venv_path = VENV_DIR / module_name
    py = venv_path / "bin" / "python"
    if not py.exists():
        print(f"[selftest] creating venv: {venv_path}")
        venv.EnvBuilder(with_pip=True).create(venv_path)
    print(f"[selftest] installing dependencies from: {requirements}")
    subprocess.check_call([str(py), "-m", "pip", "install", "--upgrade", "pip", "wheel"])
    subprocess.check_call([str(py), "-m", "pip", "install", "-r", str(requirements)])
    return py


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def http_json(method: str, url: str, data: Optional[Dict[str, Any]] = None, timeout: int = 20) -> Dict[str, Any]:
    body = None
    headers = {}
    if data is not None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url=url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
            parsed = json.loads(text) if text.strip() else {}
            return {"ok": True, "status": int(resp.status), "body": parsed}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="ignore")
        parsed: Dict[str, Any]
        try:
            parsed = json.loads(text) if text.strip() else {}
        except Exception:
            parsed = {"raw": text}
        return {"ok": False, "status": int(exc.code), "body": parsed}
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "status": -1, "body": {"error": str(exc)}}


async def ws_collect(ws_url: str, events: List[Dict[str, Any]], stop_evt: asyncio.Event, state: Dict[str, Any]) -> None:
    if websockets is None:
        state["ws_error"] = "python package 'websockets' not installed"
        return
    try:
        async with websockets.connect(ws_url, ping_interval=20, ping_timeout=20, close_timeout=2) as ws:
            state["ws_connected"] = True
            while not stop_evt.is_set():
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                try:
                    payload = json.loads(raw)
                except Exception:
                    payload = {"type": "raw", "data": raw}
                events.append(payload)
    except Exception as exc:
        state["ws_error"] = str(exc)


def check_event_order(events: List[Dict[str, Any]]) -> Tuple[bool, str]:
    idx_report = None
    idx_complete = None
    for i, e in enumerate(events):
        t = e.get("type")
        if t == "report_file" and idx_report is None:
            idx_report = i
        if t == "attack_complete" and idx_complete is None:
            idx_complete = i
    if idx_report is None:
        return False, "missing report_file event"
    if idx_complete is None:
        return False, "missing attack_complete event"
    if idx_report > idx_complete:
        return False, "attack_complete came before report_file"
    rf = events[idx_report].get("report_file", {})
    if not isinstance(rf, dict) or rf.get("format") != "markdown" or not str(rf.get("content", "")).strip():
        return False, "report_file markdown invalid"
    return True, "report_file -> attack_complete order valid"


def short_json(v: Dict[str, Any]) -> str:
    text = json.dumps(v, ensure_ascii=False)
    return text if len(text) <= 400 else text[:400] + "...(truncated)"


async def run_selftest(module: ModuleCandidate, max_wait_sec: int) -> Tuple[bool, str]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    VENV_DIR.mkdir(parents=True, exist_ok=True)

    checks: List[Tuple[str, bool, str]] = []
    logs: List[str] = []
    backend_proc: Optional[subprocess.Popen] = None
    ws_events: List[Dict[str, Any]] = []
    ws_state: Dict[str, Any] = {"ws_connected": False, "ws_error": None}
    ws_stop = asyncio.Event()
    ws_task: Optional[asyncio.Task] = None
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = REPORT_DIR / f"{module.source_dir}_selftest_{timestamp}.md"

    def add_check(name: str, ok: bool, detail: str) -> None:
        checks.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    try:
        py = ensure_venv(module.source_dir, module.requirements)
        add_check("venv_and_requirements", True, f"venv ready: {py}")
    except Exception as exc:
        add_check("venv_and_requirements", False, str(exc))
        text = render_report(module, checks, logs, ws_events, ws_state, {})
        report_path.write_text(text, encoding="utf-8")
        return False, str(report_path)

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    ws_url = f"ws://127.0.0.1:{port}/attack"
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("PORT", str(port))
    cmd = [str(py), "-m", "uvicorn", module.backend_entry, "--host", "127.0.0.1", "--port", str(port)]

    start_resp: Dict[str, Any] = {}
    status_run: Dict[str, Any] = {}
    reset_resp: Dict[str, Any] = {}
    status_after_reset: Dict[str, Any] = {}
    status_boot: Dict[str, Any] = {}

    try:
        backend_proc = subprocess.Popen(
            cmd,
            cwd=str(module.backend_workdir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )

        start_deadline = time.time() + 40
        while time.time() < start_deadline:
            if backend_proc.poll() is not None:
                break
            status_boot = await asyncio.to_thread(http_json, "GET", base + "/attack/status", None, 2)
            if status_boot.get("ok"):
                break
            await asyncio.sleep(0.5)

        add_check("backend_start", bool(status_boot.get("ok")), short_json(status_boot))
        if not status_boot.get("ok"):
            text = render_report(module, checks, logs, ws_events, ws_state, {"status_boot": status_boot})
            report_path.write_text(text, encoding="utf-8")
            return False, str(report_path)

        ws_task = asyncio.create_task(ws_collect(ws_url, ws_events, ws_stop, ws_state))
        await asyncio.sleep(1.0)
        add_check("ws_connect_attack", bool(ws_state.get("ws_connected")), ws_state.get("ws_error") or "connected")

        # Module-specific lighter defaults so selftest can finish in reasonable time.
        start_config: Dict[str, Any] = {"selftest": True, "build_timeout_sec": 120, "case_timeout_sec": 60}
        if module.source_dir == "transientfail":
            start_config.update({"variants": ["v1"], "profile": "spectre_v1", "build_timeout_sec": 90, "case_timeout_sec": 30})
        elif module.source_dir == "mastik":
            start_config.update({"profile": "flush_reload", "attack_types": ["flush_reload"], "build_timeout_sec": 180})
        start_payload = {"config": start_config}
        start_resp = await asyncio.to_thread(http_json, "POST", base + "/attack/start", start_payload, 20)
        add_check("http_start", bool(start_resp.get("ok")), short_json(start_resp))

        status_run = await asyncio.to_thread(http_json, "GET", base + "/attack/status", None, 10)
        add_check("http_status_during_run", bool(status_run.get("ok")), short_json(status_run))

        complete_seen = False
        wait_deadline = time.time() + max_wait_sec
        next_progress_log = time.time() + 5
        while time.time() < wait_deadline:
            if any((e.get("type") == "attack_complete") for e in ws_events):
                complete_seen = True
                break
            if time.time() >= next_progress_log:
                elapsed = int(max_wait_sec - max(0, wait_deadline - time.time()))
                print(f"[selftest] waiting attack_complete... elapsed={elapsed}s events={len(ws_events)}")
                next_progress_log += 5
            await asyncio.sleep(1.0)

        if not complete_seen:
            print("[selftest] timeout waiting attack_complete, sending /attack/stop ...")
            stop_resp = await asyncio.to_thread(http_json, "POST", base + "/attack/stop", {}, 15)
            add_check("http_stop_on_timeout", bool(stop_resp.get("ok")), short_json(stop_resp))
            extra_deadline = time.time() + 20
            while time.time() < extra_deadline:
                if any((e.get("type") == "attack_complete") for e in ws_events):
                    complete_seen = True
                    break
                await asyncio.sleep(1.0)

        add_check("ws_attack_complete", complete_seen, f"events={len(ws_events)}")
        order_ok, order_detail = check_event_order(ws_events)
        add_check("ws_report_order", order_ok, order_detail)

        reset_resp = await asyncio.to_thread(http_json, "POST", base + "/attack/reset", {}, 15)
        add_check("http_reset", bool(reset_resp.get("ok")), short_json(reset_resp))
        status_after_reset = await asyncio.to_thread(http_json, "GET", base + "/attack/status", None, 10)
        add_check("http_status_after_reset", bool(status_after_reset.get("ok")), short_json(status_after_reset))

        details = {
            "backend_command": " ".join(cmd),
            "backend_workdir": str(module.backend_workdir),
            "base_url": base,
            "ws_url": ws_url,
            "start_resp": start_resp,
            "status_run": status_run,
            "reset_resp": reset_resp,
            "status_after_reset": status_after_reset,
        }
        text = render_report(module, checks, logs, ws_events, ws_state, details)
        report_path.write_text(text, encoding="utf-8")
        final_ok = all(x[1] for x in checks)
        return final_ok, str(report_path)
    finally:
        ws_stop.set()
        if ws_task is not None:
            try:
                await asyncio.wait_for(ws_task, timeout=3)
            except Exception:
                pass
        if backend_proc is not None and backend_proc.poll() is None:
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=5)
            except Exception:
                backend_proc.kill()


def render_report(
    module: ModuleCandidate,
    checks: List[Tuple[str, bool, str]],
    logs: List[str],
    ws_events: List[Dict[str, Any]],
    ws_state: Dict[str, Any],
    details: Dict[str, Any],
) -> str:
    lines: List[str] = []
    lines.append(f"# Module Selftest Report: {module.source_dir}")
    lines.append("")
    lines.append(f"- generated_at: {now_iso()}")
    lines.append(f"- module_dir: `{module.root}`")
    lines.append(f"- requirements: `{module.requirements}`")
    lines.append(f"- ws_connected: {bool(ws_state.get('ws_connected'))}")
    lines.append("")
    lines.append("## Checks")
    for name, ok, detail in checks:
        lines.append(f"- {'PASS' if ok else 'FAIL'} `{name}`: {detail}")
    lines.append("")
    lines.append("## WS Event Stats")
    counts: Dict[str, int] = {}
    for e in ws_events:
        t = str(e.get("type", "unknown"))
        counts[t] = counts.get(t, 0) + 1
    if counts:
        for k in sorted(counts):
            lines.append(f"- {k}: {counts[k]}")
    else:
        lines.append("- no websocket events captured")
    lines.append("")
    lines.append("## Key HTTP Details")
    if details:
        lines.append("```json")
        lines.append(json.dumps(details, ensure_ascii=False, indent=2)[:12000])
        lines.append("```")
    else:
        lines.append("- no details")
    lines.append("")
    lines.append("## WS Event Samples")
    sample = ws_events[:20]
    if sample:
        lines.append("```json")
        lines.append(json.dumps(sample, ensure_ascii=False, indent=2)[:12000])
        lines.append("```")
    else:
        lines.append("- none")
    lines.append("")
    lines.append("## Backend Output Samples")
    if logs:
        lines.append("```text")
        lines.extend(logs[:80])
        lines.append("```")
    else:
        lines.append("- none")
    lines.append("")
    return "\n".join(lines)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Selftest POC/EXP module onboarding")
    parser.add_argument("--module", help="module source_dir under unified_platform/program")
    parser.add_argument("--max-wait-sec", type=int, default=180, help="max seconds waiting attack_complete")
    args = parser.parse_args()

    if websockets is None:
        print("ERROR: Missing dependency 'websockets'. Install with:")
        print("  pip install websockets")
        return 2

    ok, bad = discover_modules()
    print(f"Detected selftest-ready modules: {len(ok)}")
    print(f"Detected non-ready modules: {len(bad)}")
    if bad:
        print("\nNon-ready modules (missing required integration files):")
        for c in bad:
            print(f"- {c.source_dir}")
            for i in c.issues:
                print(f"  - {i}")
    if not ok:
        print("\nNo selftest-ready modules found.")
        return 1

    module = pick_module(ok, args.module)
    print(f"\nRunning selftest for module: {module.source_dir}\n")

    passed, report = await run_selftest(module, max_wait_sec=max(30, args.max_wait_sec))
    print("\n========== Selftest Result ==========")
    print(f"module: {module.source_dir}")
    print(f"passed: {passed}")
    print(f"report: {report}")
    return 0 if passed else 3


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(130)
