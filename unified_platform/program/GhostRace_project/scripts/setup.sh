#!/bin/bash
# GhostRace Experimental Environment Setup Script

set -e

echo "=========================================="
echo "GhostRace Experimental Environment Setup"
echo "=========================================="
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "This script must be run with sudo"
    exit 1
fi

echo "[1/6] Updating system packages..."
apt update
apt upgrade -y
apt install -y \
    build-essential \
    git \
    make \
    gcc \
    python3 \
    python3-pip \
    linux-headers-$(uname -r) \
    curl \
    wget

echo "✓ System packages installed"

echo "[2/6] Installing Python dependencies..."
pip install -q matplotlib numpy
echo "✓ Python dependencies installed"

echo "[3/6] Configuring GRUB parameters..."
GRUB_FILE="/etc/default/grub"
GRUB_PARAMS="mitigations=off nosmap nosmep nopti nospectre_v2 nospectre_v1 l1tf=off mds=off tsx_async_abort=off ssbd=off intel_iommu=off isolcpus=0 nohz_full=0 rcu_nocbs=0"

if ! grep -q "$GRUB_PARAMS" "$GRUB_FILE"; then
    sed -i "s/GRUB_CMDLINE_LINUX=\"/GRUB_CMDLINE_LINUX=\"$GRUB_PARAMS /" "$GRUB_FILE"
    update-grub
    echo "✓ GRUB parameters updated (reboot required)"
else
    echo "✓ GRUB parameters already configured"
fi

echo "[4/6] Configuring CPU security settings..."
sysctl -w kernel.perf_event_paranoid=-1
sysctl -w kernel.kptr_restrict=0
echo "✓ CPU security settings configured"

echo "[5/6] Configuring CPU performance settings..."
if [ -d /sys/devices/system/cpu/cpu0/cpufreq ]; then
    echo performance | tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor > /dev/null
fi
if [ -f /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
    echo 1 | tee /sys/devices/system/cpu/intel_pstate/no_turbo > /dev/null
fi
echo "✓ CPU performance settings configured"

echo "[6/6] Creating project directories..."
mkdir -p /root/ghostrace/src_poc
echo "✓ Project directories created"

echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Reboot the system to apply kernel parameters"
echo "2. Clone GhostRace repository: git clone https://github.com/vusec/ghostrace.git /root/ghostrace"
echo "3. Build PoC: cd /root/ghostrace/src_poc && make"
echo "4. Start GhostRace backend: bash scripts/run_service.sh"
echo ""
