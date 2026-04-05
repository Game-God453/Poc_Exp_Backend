#!/bin/bash

# Simple wrapper to build and run GhostRace PoC
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POC_DIR="$BASE_DIR/poc/ghostrace/src_poc"

echo "[1/2] Build GhostRace PoC"
cd "$POC_DIR"
make clean
make || true

echo "[2/2] Run GhostRace PoC"
sudo -i -u gr -n "$POC_DIR/src"

echo "GhostRace PoC execution finished"
