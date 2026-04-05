#!/bin/bash

# run_bpi_poc.sh: One-click runner for the core BPI project workflow
# Usage: cd /path/to/BPI_project && sudo bash run_bpi_poc.sh
# Note: This script builds the kernel module, loads ap.ko, builds the PoC,
# adjusts system settings, runs the PoC, and saves the results.

set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POC_DIR="$BASE_DIR/poc/bprc/experiments"
KMOD_DIR="$POC_DIR/uarch-research-fw/kmod_ap"
EXP_DIR="$POC_DIR/exp-leak-supervisor"
RESULT_LOG="$BASE_DIR/bpi_poc_result.log"

run_sudo() {
  if [ -n "${BPI_SUDO_PWD:-}" ]; then
    printf '%s\n' "$BPI_SUDO_PWD" | sudo -S -p '' "$@"
  else
    sudo -n "$@"
  fi
}

# 1. Build the kernel module
echo "[1/4] Building kernel module: $KMOD_DIR"
cd "$KMOD_DIR"
make clean && make
sudo rmmod ap || true

# Try to load the module; if already loaded, skip insertion
if lsmod | grep -q '^ap\b'; then
  echo "[OK] ap.ko already loaded, skipping insmod"
else
  run_sudo insmod ap.ko
  if lsmod | grep -q '^ap\b'; then
    echo "[OK] ap.ko loaded"
  else
    echo "[ERROR] ap.ko is not loaded, please check error messages" >&2
    exit 1
  fi
fi

# 2. Build the exp-leak-supervisor PoC
echo "[2/4] Building exp-leak-supervisor PoC"
cd "$EXP_DIR"
make clean && make MARCH=tigerlake

# 3. Apply system settings
echo "[3/4] Applying system settings"
run_sudo sysctl -w kernel.perf_event_paranoid=-1
run_sudo sysctl -w kernel.kptr_restrict=0
if [ -f /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
  echo 1 | run_sudo tee /sys/devices/system/cpu/intel_pstate/no_turbo >/dev/null
fi
if [ -d /sys/devices/system/cpu/cpu0/cpufreq ]; then
  echo performance | run_sudo tee /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor >/dev/null
fi

# 4. Run the PoC (manual verification)
echo "[4/4] Running PoC"
taskset -c 0 "$EXP_DIR/main" 0

echo "BPI PoC finished"