#!/usr/bin/env bash
set -euo pipefail

# Entry point for local one-click startup (module side)
# Replace with real logic.

cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
