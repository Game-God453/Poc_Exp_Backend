#!/usr/bin/env bash
set -euo pipefail

echo "Setting up RetBleed api_server virtualenv and dependencies"
cd "$(dirname "$0")/.."
cd api_server

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

echo "Setup complete"
