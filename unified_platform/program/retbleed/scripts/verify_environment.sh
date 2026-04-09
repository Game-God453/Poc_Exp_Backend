#!/usr/bin/env bash
set -euo pipefail

echo "Verify basic environment for RetBleed PoC"
python3 --version || { echo "python3 not found"; exit 1; }
command -v gcc >/dev/null 2>&1 || echo "gcc not found (needed to compile PoC C code)"

echo "Check PoC folder:"
ls -la ../poc || true

echo "Done"
