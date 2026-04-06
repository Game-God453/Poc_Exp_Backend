#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
pip install -r api_server/requirements.txt
export MELTDOWN_POC_ROOT="$PWD/api_server/poc"
cd api_server
python3 main.py
