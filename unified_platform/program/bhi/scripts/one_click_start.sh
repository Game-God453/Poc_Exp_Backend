#!/usr/bin/env bash
set -e
set -u
# Enable pipefail only when running under bash that supports it
if [ -n "${BASH_VERSION-}" ]; then
	set -o pipefail
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/api_server"
REQUIREMENTS_FILE="$ROOT_DIR/requirements.txt"

PYTHON_BIN="python3"
WORKSPACE_VENV_PY="$ROOT_DIR/../../../../.venv/bin/python"

if python3 -m venv .venv >/dev/null 2>&1; then
	PYTHON_BIN="$ROOT_DIR/api_server/.venv/bin/python"
else
	if [ -x "$WORKSPACE_VENV_PY" ]; then
		PYTHON_BIN="$WORKSPACE_VENV_PY"
		echo "[WARN] python3-venv is unavailable; using workspace venv: $PYTHON_BIN"
	else
		echo "[WARN] python3-venv is unavailable; fallback to system python environment."
	fi
fi

if ! "$PYTHON_BIN" -m pip install -r "$REQUIREMENTS_FILE"; then
	if [ "$PYTHON_BIN" = "python3" ]; then
		echo "[WARN] Retrying pip install with --break-system-packages"
		"$PYTHON_BIN" -m pip install --break-system-packages -r "$REQUIREMENTS_FILE"
	else
		exit 1
	fi
fi

exec "$PYTHON_BIN" -m uvicorn main:app --host 0.0.0.0 --port "${PORT:-4050}"
