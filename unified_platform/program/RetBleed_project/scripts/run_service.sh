#!/usr/bin/env bash
set -euo pipefail

# Run the RetBleed API server (assumes virtualenv activated)
cd "$(dirname "$0")/.."
cd api_server
python main.py
