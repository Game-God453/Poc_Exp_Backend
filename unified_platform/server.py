#!/usr/bin/env python3
import json
import os
import secrets
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
REGISTRY_PATH = BASE_DIR / "module_registry.json"
STORAGE_DIR = BASE_DIR / "storage"
BUNDLE_DIR = STORAGE_DIR / "bundles"
PROGRAMS_DIR = BASE_DIR / "program"
SESSION_STATE: Dict[str, Dict[str, Any]] = {}
STANDARD_API_DOC = "API.md"
STANDARD_ONE_CLICK_SCRIPT = "scripts/one_click_start.sh"
STANDARD_MODULE_SPEC = "module_spec.json"
STANDARD_REQUIREMENTS_CANDIDATES = [
    "requirements.txt",
    "api_server/requirements.txt",
    "backend/requirements.txt",
]

PLATFORM_BIND_HOST = os.getenv("PLATFORM_BIND_HOST", "0.0.0.0").strip() or "0.0.0.0"
try:
    PLATFORM_BIND_PORT = int(os.getenv("PLATFORM_BIND_PORT", "8090"))
except ValueError:
    PLATFORM_BIND_PORT = 8090
PLATFORM_PUBLIC_SCHEME = os.getenv("PLATFORM_PUBLIC_SCHEME", "http").strip() or "http"
PLATFORM_PUBLIC_HOST = os.getenv("PLATFORM_PUBLIC_HOST", "127.0.0.1").strip() or "127.0.0.1"
PUBLIC_BASE_URL = os.getenv(
    "PLATFORM_PUBLIC_BASE_URL",
    f"{PLATFORM_PUBLIC_SCHEME}://{PLATFORM_PUBLIC_HOST}:{PLATFORM_BIND_PORT}",
).rstrip("/")

app = FastAPI(title="POC/EXP Bundle Orchestrator", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ignore_patterns(_src: str, names: List[str]) -> Set[str]:
    ignored: Set[str] = set()
    blocked = {
        ".git",
        "venv",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        "node_modules",
    }
    for name in names:
        if name in blocked or name.endswith(".pyc"):
            ignored.add(name)
    return ignored


def load_registry() -> Dict[str, Any]:
    with REGISTRY_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _ensure_dirs() -> None:
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)


def _merge_payload(default_payload: Optional[Dict[str, Any]], params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    merged = dict(default_payload or {})
    merged.update(params or {})
    return merged


def _new_module_event_state(modules: List[str]) -> Dict[str, Dict[str, Any]]:
    return {
        m: {
            "report_file_seen": False,
            "report_file_valid": False,
            "attack_complete_seen": False,
        }
        for m in modules
    }


class BundleCreateRequest(BaseModel):
    modules: List[str] = Field(..., min_length=1)
    auto_start: bool = False
    ttl_hours: int = Field(default=24, ge=1, le=168)


class BundleCreateResponse(BaseModel):
    bundle_id: str
    session_id: str
    command: str
    launcher_url: str
    download_url: str
    agent_ws_url: str
    frontend_ws_url: str
    expires_at: str
    commands: List[Dict[str, Any]] = Field(default_factory=list)
    estimated_runtime: Dict[str, Any] = Field(default_factory=dict)


class WrappedCommandRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict)


@app.get("/api/v1/modules")
def list_modules() -> Dict[str, Any]:
    registry = load_registry()
    return {
        "timestamp": utc_now_iso(),
        "count": len(registry),
        "modules": registry,
    }


def _read_json_if_exists(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _read_text_if_exists(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def _module_root(module_cfg: Dict[str, Any]) -> Path:
    return PROGRAMS_DIR / module_cfg["source_dir"]


def _module_spec(module_cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    return _read_json_if_exists(_module_root(module_cfg) / STANDARD_MODULE_SPEC)


def _module_platforms(module_cfg: Dict[str, Any]) -> Set[str]:
    spec = _module_spec(module_cfg) or {}
    raw = spec.get("platforms", ["linux"])
    platforms = {str(x).lower() for x in raw if str(x).strip()}
    platforms = {x for x in platforms if x in {"linux", "windows"}}
    if not platforms:
        platforms = {"linux"}
    return platforms


def _module_eta_range(module_cfg: Dict[str, Any]) -> Dict[str, int]:
    spec = _module_spec(module_cfg) or {}
    eta = spec.get("estimated_runtime_seconds", {})
    if isinstance(eta, dict):
        try:
            min_s = int(eta.get("min", 0))
            max_s = int(eta.get("max", min_s))
            return {"min": min_s, "max": max_s}
        except Exception:
            pass
    return {"min": 0, "max": 0}


def _module_sudo_requirements(module_name: str, module_cfg: Dict[str, Any]) -> Optional[Dict[str, str]]:
    spec = _module_spec(module_cfg) or {}
    sudo = spec.get("sudo", {})
    if not isinstance(sudo, dict):
        return None
    if not bool(sudo.get("required", False)):
        return None
    env_var = str(sudo.get("env_var", "")).strip() or "PLATFORM_SUDO_PASSWORD"
    prompt = str(sudo.get("prompt", "")).strip() or f"{module_name} requires sudo privileges"
    return {"module": module_name, "env_var": env_var, "prompt": prompt}


@app.get("/api/v1/modules/docs")
def module_docs() -> Dict[str, Any]:
    registry = load_registry()
    result: Dict[str, Any] = {}
    for name, cfg in registry.items():
        root = _module_root(cfg)
        result[name] = {
            "module_spec": _read_json_if_exists(root / STANDARD_MODULE_SPEC),
            "api_doc_markdown": _read_text_if_exists(root / STANDARD_API_DOC),
        }
    return {"timestamp": utc_now_iso(), "modules": result}


def _validate_module_standard(module_name: str, module_cfg: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    source_dir = module_cfg["source_dir"]
    if "/" in source_dir or "\\" in source_dir:
        issues.append("source_dir must be module folder name only (relative to unified_platform/program)")
    module_root = _module_root(module_cfg)
    if not module_root.exists():
        issues.append(f"module root not found in unified_platform/program: {source_dir}")

    api_doc = module_root / STANDARD_API_DOC
    if not api_doc.exists():
        issues.append(f"missing {STANDARD_API_DOC}")

    one_click = module_root / STANDARD_ONE_CLICK_SCRIPT
    if not one_click.exists():
        issues.append(f"missing {STANDARD_ONE_CLICK_SCRIPT}")

    module_spec = module_root / STANDARD_MODULE_SPEC
    spec = _read_json_if_exists(module_spec)
    if spec is None:
        issues.append(f"missing {STANDARD_MODULE_SPEC}")
    else:
        platforms = spec.get("platforms", [])
        if not isinstance(platforms, list) or not platforms:
            issues.append("module_spec.platforms must be a non-empty array")
        elif not all(str(p).lower() in {"linux", "windows"} for p in platforms):
            issues.append("module_spec.platforms only supports linux/windows")
        phase_count = spec.get("phase_count")
        if not isinstance(phase_count, int) or phase_count <= 2:
            issues.append("module_spec.phase_count must be integer > 2")
        eta = spec.get("estimated_runtime_seconds")
        if not isinstance(eta, dict) or "min" not in eta or "max" not in eta:
            issues.append("module_spec.estimated_runtime_seconds must include min/max")
        event_stream = spec.get("event_stream")
        if not isinstance(event_stream, dict):
            issues.append("module_spec.event_stream must be object")
        else:
            if event_stream.get("protocol") != "websocket":
                issues.append("module_spec.event_stream.protocol must be websocket")
            if event_stream.get("path") != "/attack":
                issues.append("module_spec.event_stream.path must be /attack")

    has_requirements = any((module_root / rel).exists() for rel in STANDARD_REQUIREMENTS_CANDIDATES)
    if not has_requirements:
        issues.append(
            "missing requirements file (expected one of: "
            + ", ".join(STANDARD_REQUIREMENTS_CANDIDATES)
            + ")"
        )

    control = module_cfg.get("control", {})
    required_actions = {"start", "stop", "reset", "status"}
    missing_actions = sorted(required_actions - set(control.keys()))
    if missing_actions:
        issues.append(f"missing control actions in registry: {missing_actions}")
    else:
        required_http = {
            "start": ("POST", "/attack/start"),
            "stop": ("POST", "/attack/stop"),
            "reset": ("POST", "/attack/reset"),
            "status": ("GET", "/attack/status"),
        }
        for action, (method, path) in required_http.items():
            item = control.get(action, {})
            if item.get("type") != "http" or item.get("method", "").upper() != method or item.get("path") != path:
                issues.append(f"control.{action} must be http {method} {path}")

    event_stream = module_cfg.get("event_stream", {})
    if event_stream.get("type") != "websocket_json":
        issues.append("event_stream.type must be websocket_json")
    if not str(event_stream.get("url", "")).endswith("/attack"):
        issues.append("event_stream.url must end with /attack")

    return issues


@app.get("/api/v1/registry/validate")
def validate_registry() -> Dict[str, Any]:
    registry = load_registry()
    results: Dict[str, Any] = {}
    total_issues = 0
    for module_name, cfg in registry.items():
        issues = _validate_module_standard(module_name, cfg)
        results[module_name] = {"valid": not issues, "issues": issues}
        total_issues += len(issues)
    return {
        "timestamp": utc_now_iso(),
        "standard": {
            "programs_dir": str(PROGRAMS_DIR),
            "api_doc": STANDARD_API_DOC,
            "one_click_script": STANDARD_ONE_CLICK_SCRIPT,
            "module_spec": STANDARD_MODULE_SPEC,
            "requirements_candidates": STANDARD_REQUIREMENTS_CANDIDATES,
            "required_control_actions": ["start", "stop", "reset", "status"],
            "fixed_protocols": {
                "control": "http",
                "event_stream": "websocket_json",
            },
        },
        "summary": {"modules": len(results), "total_issues": total_issues},
        "results": results,
    }


def _create_single_bundle(registry: Dict[str, Any], modules: List[str], auto_start: bool, ttl_hours: int) -> Dict[str, Any]:
    bundle_id = uuid.uuid4().hex[:16]
    session_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(24)
    created_at = datetime.now(timezone.utc)
    expires_at_dt = created_at + timedelta(hours=ttl_hours)

    bundle_root = BUNDLE_DIR / bundle_id
    payload_root = bundle_root / "payload"
    runtime_root = payload_root / "runtime"
    agent_root = payload_root / "agent"
    runtime_root.mkdir(parents=True, exist_ok=True)
    agent_root.mkdir(parents=True, exist_ok=True)
    sudo_requirements: List[Dict[str, str]] = []

    for module_name in modules:
        sudo_req = _module_sudo_requirements(module_name, registry[module_name])
        if sudo_req:
            sudo_requirements.append(sudo_req)
        source_dir = registry[module_name]["source_dir"]
        src = PROGRAMS_DIR / source_dir
        if not src.exists():
            raise HTTPException(status_code=500, detail=f"Module source dir missing under unified_platform/program: {source_dir}")
        dst = runtime_root / source_dir
        shutil.copytree(src, dst, ignore=_ignore_patterns, dirs_exist_ok=True)

    shutil.copy2(BASE_DIR / "agent" / "agent.py", agent_root / "agent.py")
    manifest = {
        "bundle_id": bundle_id,
        "session_id": session_id,
        "token": token,
        "created_at": utc_now_iso(),
        "expires_at": expires_at_dt.isoformat().replace("+00:00", "Z"),
        "auto_start": auto_start,
        "selected_modules": modules,
        "registry": {k: registry[k] for k in modules},
    }
    with (payload_root / "manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    with (payload_root / "requirements.txt").open("w", encoding="utf-8") as f:
        f.write("aiohttp==3.10.10\nwebsockets==12.0\n")

    archive_base = bundle_root / "bundle"
    archive_path = shutil.make_archive(str(archive_base), "zip", root_dir=payload_root)
    SESSION_STATE[session_id] = {
        "bundle_id": bundle_id,
        "token": token,
        "modules": modules,
        "created_at": utc_now_iso(),
        "expires_at": expires_at_dt.isoformat().replace("+00:00", "Z"),
        "agent_connected": False,
        "agent_ws": None,
        "frontend_ws": set(),
        "module_event_state": _new_module_event_state(modules),
        "sudo_requirements": sudo_requirements,
    }
    with (bundle_root / "meta.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "bundle_id": bundle_id,
                "session_id": session_id,
                "token": token,
                "archive_path": archive_path,
                "created_at": utc_now_iso(),
                "expires_at": expires_at_dt.isoformat().replace("+00:00", "Z"),
                "modules": modules,
                "sudo_requirements": sudo_requirements,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    ws_base = PUBLIC_BASE_URL.replace("http://", "ws://").replace("https://", "wss://")
    launcher_sh = f"{PUBLIC_BASE_URL}/api/v1/bundles/{bundle_id}/launcher.sh?session_id={session_id}&token={token}"
    launcher_ps1 = f"{PUBLIC_BASE_URL}/api/v1/bundles/{bundle_id}/launcher.ps1?session_id={session_id}&token={token}"
    return {
        "bundle_id": bundle_id,
        "session_id": session_id,
        "token": token,
        "launcher_sh": launcher_sh,
        "launcher_ps1": launcher_ps1,
        "download_url": f"{PUBLIC_BASE_URL}/api/v1/bundles/{bundle_id}/download",
        "agent_ws_url": f"{ws_base}/ws/agent/{session_id}?token={token}",
        "frontend_ws_url": f"{ws_base}/ws/frontend/{session_id}",
        "expires_at": expires_at_dt.isoformat().replace("+00:00", "Z"),
        "bash_command": f"curl -fsSL '{launcher_sh}' | bash",
        "powershell_command": f"powershell -ExecutionPolicy Bypass -Command \"iwr -useb '{launcher_ps1}' | iex\"",
    }


@app.post("/api/v1/bundles/create", response_model=BundleCreateResponse)
def create_bundle(req: BundleCreateRequest) -> BundleCreateResponse:
    _ensure_dirs()
    registry = load_registry()
    unknown = [m for m in req.modules if m not in registry]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown modules: {unknown}")

    violations: Dict[str, List[str]] = {}
    for module_name in req.modules:
        issues = _validate_module_standard(module_name, registry[module_name])
        if issues:
            violations[module_name] = issues
    if violations:
        raise HTTPException(status_code=400, detail={"message": "Standard validation failed", "violations": violations})

    supports = {m: _module_platforms(registry[m]) for m in req.modules}
    all_linux = all("linux" in supports[m] for m in req.modules)
    all_windows = all("windows" in supports[m] for m in req.modules)
    plans: List[Dict[str, Any]] = []
    if all_linux:
        plans = [{"platform": "linux", "modules": req.modules}]
    elif all_windows:
        plans = [{"platform": "windows", "modules": req.modules}]
    else:
        linux_modules = [m for m in req.modules if "linux" in supports[m]]
        windows_modules = [m for m in req.modules if "windows" in supports[m]]
        if linux_modules:
            plans.append({"platform": "linux", "modules": linux_modules})
        if windows_modules:
            plans.append({"platform": "windows", "modules": windows_modules})

    command_items: List[Dict[str, Any]] = []
    for plan in plans:
        single = _create_single_bundle(registry, plan["modules"], req.auto_start, req.ttl_hours)
        eta_min = sum(_module_eta_range(registry[m])["min"] for m in plan["modules"])
        eta_max = sum(_module_eta_range(registry[m])["max"] for m in plan["modules"])
        command = single["bash_command"] if plan["platform"] == "linux" else single["powershell_command"]
        launcher = single["launcher_sh"] if plan["platform"] == "linux" else single["launcher_ps1"]
        command_items.append(
            {
                "platform": plan["platform"],
                "modules": plan["modules"],
                "bundle_id": single["bundle_id"],
                "session_id": single["session_id"],
                "command": command,
                "launcher_url": launcher,
                "download_url": single["download_url"],
                "frontend_ws_url": single["frontend_ws_url"],
                "agent_ws_url": single["agent_ws_url"],
                "expires_at": single["expires_at"],
                "estimated_runtime_seconds": {"min": eta_min, "max": eta_max},
            }
        )

    primary = command_items[0]
    return BundleCreateResponse(
        bundle_id=primary["bundle_id"],
        session_id=primary["session_id"],
        command=primary["command"],
        launcher_url=primary["launcher_url"],
        download_url=primary["download_url"],
        agent_ws_url=primary["agent_ws_url"],
        frontend_ws_url=primary["frontend_ws_url"],
        expires_at=primary["expires_at"],
        commands=command_items,
        estimated_runtime=primary["estimated_runtime_seconds"],
    )


@app.get("/api/v1/bundles/{bundle_id}/download")
def download_bundle(bundle_id: str) -> FileResponse:
    meta_path = BUNDLE_DIR / bundle_id / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Bundle not found")

    with meta_path.open("r", encoding="utf-8") as f:
        meta = json.load(f)

    archive_path = Path(meta["archive_path"])
    if not archive_path.exists():
        raise HTTPException(status_code=404, detail="Bundle archive missing")

    return FileResponse(path=str(archive_path), filename=f"bundle-{bundle_id}.zip", media_type="application/zip")


@app.get("/api/v1/bundles/{bundle_id}/launcher.sh", response_class=PlainTextResponse)
def launcher_script(bundle_id: str, session_id: str = Query(...), token: str = Query(...)) -> str:
    if session_id not in SESSION_STATE:
        raise HTTPException(status_code=404, detail="Session not found")
    state = SESSION_STATE[session_id]
    if state["bundle_id"] != bundle_id or state["token"] != token:
        raise HTTPException(status_code=403, detail="Invalid session or token")
    sudo_requirements: List[Dict[str, str]] = state.get("sudo_requirements", [])
    sudo_env_vars = sorted({str(x.get("env_var", "")).strip() for x in sudo_requirements if str(x.get("env_var", "")).strip()})
    sudo_modules = ", ".join(sorted({str(x.get("module", "")).strip() for x in sudo_requirements if str(x.get("module", "")).strip()}))
    sudo_prompts = "\n".join(f"- {x.get('module')}: {x.get('prompt')}" for x in sudo_requirements)
    sudo_env_export_lines = "\n".join([f"export {env_var}=\"$PLATFORM_SUDO_PASSWORD\"" for env_var in sudo_env_vars])
    sudo_prompt_block = ""
    if sudo_requirements:
        sudo_prompt_block = f"""
echo "[launcher] This bundle needs sudo for module(s): {sudo_modules}"
echo "[launcher] Reason(s):"
cat <<'__PLATFORM_SUDO_PROMPTS__'
{sudo_prompts}
__PLATFORM_SUDO_PROMPTS__
if [ ! -r /dev/tty ]; then
  echo "[launcher] No interactive TTY available for sudo password input"
  exit 1
fi
read -r -s -p "[launcher] Enter sudo password once (hidden): " PLATFORM_SUDO_PASSWORD < /dev/tty
echo
{sudo_env_export_lines}
if command -v sudo >/dev/null 2>&1; then
  printf '%s\\n' "$PLATFORM_SUDO_PASSWORD" | sudo -S -v >/dev/null 2>&1 || {{
    echo "[launcher] sudo authentication failed"
    exit 1
  }}
fi
"""

    script = f"""#!/usr/bin/env bash
set -euo pipefail

BASE_URL=\"{PUBLIC_BASE_URL}\"
BUNDLE_ID=\"{bundle_id}\"
SESSION_ID=\"{session_id}\"
TOKEN=\"{token}\"
WORKDIR=\"${{PWD}}/poc-exp-agent-${{BUNDLE_ID}}\"
ZIP_PATH=\"${{WORKDIR}}/bundle.zip\"

mkdir -p \"${{WORKDIR}}\"
echo "[launcher] Downloading bundle ${{BUNDLE_ID}} ..."
curl -fsSL \"${{BASE_URL}}/api/v1/bundles/${{BUNDLE_ID}}/download\" -o \"${{ZIP_PATH}}\"

echo "[launcher] Extracting bundle ..."
cd \"${{WORKDIR}}\"
rm -rf payload
unzip -oq \"${{ZIP_PATH}}\" -d payload
cd payload

echo "[launcher] Preparing Python virtualenv ..."
python3 -m venv .venv
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

{sudo_prompt_block}

echo "[launcher] Starting reverse-connect agent ..."
python3 agent/agent.py \\
  --manifest manifest.json \\
  --platform-base \"${{BASE_URL}}\" \\
  --session-id \"${{SESSION_ID}}\" \\
  --token \"${{TOKEN}}\"
"""
    return script


@app.get("/api/v1/bundles/{bundle_id}/launcher.ps1", response_class=PlainTextResponse)
def launcher_script_ps1(bundle_id: str, session_id: str = Query(...), token: str = Query(...)) -> str:
    if session_id not in SESSION_STATE:
        raise HTTPException(status_code=404, detail="Session not found")
    state = SESSION_STATE[session_id]
    if state["bundle_id"] != bundle_id or state["token"] != token:
        raise HTTPException(status_code=403, detail="Invalid session or token")
    sudo_requirements: List[Dict[str, str]] = state.get("sudo_requirements", [])
    sudo_env_vars = sorted({str(x.get("env_var", "")).strip() for x in sudo_requirements if str(x.get("env_var", "")).strip()})
    sudo_modules = ", ".join(sorted({str(x.get("module", "")).strip() for x in sudo_requirements if str(x.get("module", "")).strip()}))
    sudo_prompts = "\n".join(f"- {x.get('module')}: {x.get('prompt')}" for x in sudo_requirements)
    sudo_ps_env = "\n".join([f"$env:{env_var} = $plainPwd" for env_var in sudo_env_vars])
    sudo_ps_block = ""
    if sudo_requirements:
        sudo_ps_block = f"""
Write-Host '[launcher] This bundle needs elevated privilege for module(s): {sudo_modules}'
Write-Host '[launcher] Reason(s):'
@'
{sudo_prompts}
'@ | Write-Host
$secPwd = Read-Host '[launcher] Enter sudo password once (hidden)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPwd)
$plainPwd = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
{sudo_ps_env}
"""

    script = f"""$ErrorActionPreference = 'Stop'
$BASE_URL = '{PUBLIC_BASE_URL}'
$BUNDLE_ID = '{bundle_id}'
$SESSION_ID = '{session_id}'
$TOKEN = '{token}'
$WORKDIR = Join-Path (Get-Location) ('poc-exp-agent-' + $BUNDLE_ID)
$ZIP_PATH = Join-Path $WORKDIR 'bundle.zip'

New-Item -ItemType Directory -Force -Path $WORKDIR | Out-Null
Write-Host '[launcher] Downloading bundle ...'
Invoke-WebRequest -Uri \"$BASE_URL/api/v1/bundles/$BUNDLE_ID/download\" -OutFile $ZIP_PATH

Write-Host '[launcher] Extracting bundle ...'
$PAYLOAD = Join-Path $WORKDIR 'payload'
if (Test-Path $PAYLOAD) {{ Remove-Item -Recurse -Force $PAYLOAD }}
Expand-Archive -Path $ZIP_PATH -DestinationPath $PAYLOAD -Force
Set-Location $PAYLOAD

Write-Host '[launcher] Preparing Python virtualenv ...'
python -m venv .venv
. .\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

{sudo_ps_block}

Write-Host '[launcher] Starting reverse-connect agent ...'
python .\\agent\\agent.py --manifest manifest.json --platform-base $BASE_URL --session-id $SESSION_ID --token $TOKEN
"""
    return script


@app.get("/api/v1/sessions/{session_id}")
def get_session(session_id: str) -> Dict[str, Any]:
    state = SESSION_STATE.get(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    frontend_count = len(state.get("frontend_ws", set()))
    return {
        "session_id": session_id,
        "bundle_id": state["bundle_id"],
        "modules": state["modules"],
        "created_at": state["created_at"],
        "expires_at": state["expires_at"],
        "agent_connected": state["agent_connected"],
        "frontend_connections": frontend_count,
    }


async def _send_command_to_agent(session_id: str, module: str, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
    state = SESSION_STATE.get(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    if module not in state["modules"]:
        raise HTTPException(status_code=400, detail=f"Module not in this session: {module}")
    agent_ws = state.get("agent_ws")
    if not agent_ws:
        raise HTTPException(status_code=409, detail="Agent is offline")

    payload = {
        "type": "command",
        "action": action,
        "module": module,
        "params": params or {},
        "timestamp": utc_now_iso(),
    }
    if action == "start":
        state.setdefault("module_event_state", {}).setdefault(module, {})
        state["module_event_state"][module] = {
            "report_file_seen": False,
            "report_file_valid": False,
            "attack_complete_seen": False,
        }
    await agent_ws.send_json(payload)
    return {"accepted": True, "session_id": session_id, "module": module, "action": action}


@app.post("/api/v1/sessions/{session_id}/modules/{module}/start")
async def wrapped_start(session_id: str, module: str, req: WrappedCommandRequest) -> Dict[str, Any]:
    return await _send_command_to_agent(session_id, module, "start", req.params)


@app.post("/api/v1/sessions/{session_id}/modules/{module}/stop")
async def wrapped_stop(session_id: str, module: str, req: WrappedCommandRequest) -> Dict[str, Any]:
    return await _send_command_to_agent(session_id, module, "stop", req.params)


@app.post("/api/v1/sessions/{session_id}/modules/{module}/reset")
async def wrapped_reset(session_id: str, module: str, req: WrappedCommandRequest) -> Dict[str, Any]:
    return await _send_command_to_agent(session_id, module, "reset", req.params)


@app.post("/api/v1/sessions/{session_id}/modules/{module}/status")
async def wrapped_status(session_id: str, module: str, req: WrappedCommandRequest) -> Dict[str, Any]:
    return await _send_command_to_agent(session_id, module, "status", req.params)


async def _broadcast_frontend(session_id: str, payload: Dict[str, Any]) -> None:
    state = SESSION_STATE.get(session_id)
    if not state:
        return
    payload = dict(payload)
    payload.setdefault("timestamp", utc_now_iso())
    dead = []
    for ws in state["frontend_ws"]:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        state["frontend_ws"].discard(ws)


@app.websocket("/ws/frontend/{session_id}")
async def ws_frontend(websocket: WebSocket, session_id: str) -> None:
    state = SESSION_STATE.get(session_id)
    if not state:
        await websocket.close(code=4404, reason="Session not found")
        return

    await websocket.accept()
    state["frontend_ws"].add(websocket)

    await websocket.send_json(
        {
            "type": "frontend_connected",
            "session_id": session_id,
            "agent_connected": state["agent_connected"],
            "modules": state["modules"],
            "timestamp": utc_now_iso(),
        }
    )

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type", "command")
            if msg_type == "command":
                agent_ws = state.get("agent_ws")
                if not agent_ws:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": "Agent is offline",
                            "timestamp": utc_now_iso(),
                        }
                    )
                    continue
                payload = {
                    "type": "command",
                    "action": msg.get("action"),
                    "module": msg.get("module"),
                    "params": msg.get("params", {}),
                    "timestamp": utc_now_iso(),
                }
                await agent_ws.send_json(payload)
            else:
                await websocket.send_json({"type": "warning", "message": f"Unknown frontend message type: {msg_type}"})
    except WebSocketDisconnect:
        state["frontend_ws"].discard(websocket)


@app.websocket("/ws/agent/{session_id}")
async def ws_agent(websocket: WebSocket, session_id: str, token: str = Query(...)) -> None:
    state = SESSION_STATE.get(session_id)
    if not state:
        await websocket.close(code=4404, reason="Session not found")
        return
    if state["token"] != token:
        await websocket.close(code=4403, reason="Invalid token")
        return

    await websocket.accept()
    state["agent_connected"] = True
    state["agent_ws"] = websocket

    await _broadcast_frontend(
        session_id,
        {
            "type": "agent_status",
            "status": "connected",
            "session_id": session_id,
        },
    )

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type", "agent_event")

            if msg_type == "module_event":
                module = msg.get("module")
                payload = msg.get("payload")
                module_states = state.setdefault("module_event_state", {})
                module_state = module_states.setdefault(
                    module,
                    {
                        "report_file_seen": False,
                        "report_file_valid": False,
                        "attack_complete_seen": False,
                    },
                )

                event_type = payload.get("type") if isinstance(payload, dict) else None
                if event_type == "report_file":
                    module_state["report_file_seen"] = True
                    report_file = payload.get("report_file") if isinstance(payload, dict) else None
                    is_valid = (
                        isinstance(report_file, dict)
                        and report_file.get("format") == "markdown"
                        and isinstance(report_file.get("content"), str)
                        and bool(report_file.get("content", "").strip())
                    )
                    module_state["report_file_valid"] = is_valid
                    if not is_valid:
                        await _broadcast_frontend(
                            session_id,
                            {
                                "type": "warning",
                                "module": module,
                                "message": "report_file event invalid: require report_file.format=markdown and non-empty report_file.content",
                            },
                        )
                elif event_type == "attack_complete":
                    module_state["attack_complete_seen"] = True
                    if not module_state.get("report_file_seen"):
                        await _broadcast_frontend(
                            session_id,
                            {
                                "type": "error",
                                "module": module,
                                "message": "Protocol violation: attack_complete received before report_file(markdown)",
                            },
                        )
                    elif not module_state.get("report_file_valid"):
                        await _broadcast_frontend(
                            session_id,
                            {
                                "type": "warning",
                                "module": module,
                                "message": "Protocol warning: attack_complete received but previous report_file(markdown) was invalid",
                            },
                        )

                await _broadcast_frontend(session_id, msg)
            elif msg_type in {"module_status", "agent_log", "agent_error", "agent_ready", "module_result", "agent_heartbeat"}:
                await _broadcast_frontend(session_id, msg)
            else:
                await _broadcast_frontend(
                    session_id,
                    {
                        "type": "agent_passthrough",
                        "payload": msg,
                    },
                )
    except WebSocketDisconnect:
        state["agent_connected"] = False
        state["agent_ws"] = None
        await _broadcast_frontend(
            session_id,
            {
                "type": "agent_status",
                "status": "disconnected",
                "session_id": session_id,
            },
        )


if __name__ == "__main__":
    import uvicorn

    _ensure_dirs()
    uvicorn.run("server:app", host=PLATFORM_BIND_HOST, port=PLATFORM_BIND_PORT, reload=False)
