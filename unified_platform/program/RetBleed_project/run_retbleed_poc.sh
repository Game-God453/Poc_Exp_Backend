#!/usr/bin/env bash
set -euo pipefail

# Run RetBleed PoC following the steps in RetBleed_Report.md
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
POC_DIR="$ROOT_DIR/poc/retbleed_intel/pocs"
KMOD_DIR="$POC_DIR/kmod_retbleed_poc"

sudo_cmd() {
  if [ -n "${RETBLEED_SUDO_PWD:-}" ]; then
    printf '%s\n' "$RETBLEED_SUDO_PWD" | sudo -S -p '' "$@"
  else
    sudo "$@"
  fi
}

if [ ! -d "$POC_DIR" ]; then
  echo "PoC directory not found: $POC_DIR"
  exit 1
fi

if [ -d "$KMOD_DIR" ]; then
  echo "### environment_build ###"
  echo "[Step 1] Build and load kernel module in $KMOD_DIR"
  cd "$KMOD_DIR"
  echo "Running make in $KMOD_DIR"
  make
  echo "### kernel_module_load ###"
  echo "Unloading existing module (if any)"
  sudo_cmd rmmod retbleed_poc 2>/dev/null || true
  echo "Loading module retbleed_poc.ko"
  sudo_cmd insmod retbleed_poc.ko
  echo "Module dmesg (last 5 lines):"
  sudo_cmd dmesg -t | tail -5
else
  echo "Kernel module directory not found: $KMOD_DIR"
  echo "Skip module build/load. Ensure the repository layout matches RetBleed_Report.md"
fi

echo "### poc_execution ###"
echo "[Step 2] Build and run user PoC (cp_bti)"
cd "$POC_DIR"
if [ -f Makefile ]; then
  make clean || true
  make
else
  echo "Makefile not found in $POC_DIR, cannot build cp_bti"
fi

if [ -x ./cp_bti ]; then
  echo "Executing cp_bti (requires root)"
  sudo_cmd ./cp_bti
else
  echo "cp_bti binary not found or not executable. Build may have failed."
  exit 1
fi
