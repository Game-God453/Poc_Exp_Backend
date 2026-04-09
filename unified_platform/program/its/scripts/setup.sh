#!/bin/bash
# ITS Environment Setup Script
# Sets up the ITS experimental environment on Ubuntu 24.04

set -e

echo "=========================================="
echo "ITS Experimental Environment Setup"
echo "=========================================="
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "This script must be run with sudo"
    exit 1
fi

# Update system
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
    wget \
    msr-tools

echo "✓ System packages installed"

# Install Python dependencies
echo "[2/6] Installing Python dependencies..."
if [ -f "$(dirname "$0")/../api_server/requirements.txt" ]; then
    pip install -q -r "$(dirname "$0")/../api_server/requirements.txt"
    echo "✓ Python dependencies installed from api_server/requirements.txt"
else
    echo "⚠️  api_server/requirements.txt not found; installing minimal deps"
    pip install -q fastapi uvicorn pydantic python-dotenv pexpect
    echo "✓ Minimal Python dependencies installed"
fi

# Configure GRUB parameters
echo "[3/6] Configuring GRUB parameters..."
GRUB_FILE="/etc/default/grub"
GRUB_PARAMS="mitigations=off ibpb=off stibp=off nosmap nosmep nopti nospectre_v2 nospectre_v1 l1tf=off mds=off tsx_async_abort=off ssbd=off intel_iommu=off isolcpus=0 nohz_full=0 rcu_nocbs=0"

if ! grep -q "$GRUB_PARAMS" "$GRUB_FILE"; then
    sed -i "s/GRUB_CMDLINE_LINUX=\"/GRUB_CMDLINE_LINUX=\"$GRUB_PARAMS /" "$GRUB_FILE"
    update-grub
    echo "✓ GRUB parameters updated (reboot required)"
else
    echo "✓ GRUB parameters already configured"
fi

# Disable CPU mitigations
echo "[4/6] Configuring CPU security settings..."
sysctl -w kernel.perf_event_paranoid=-1
sysctl -w kernel.kptr_restrict=0

echo "✓ CPU security settings configured"

# Configure CPU governor and turbo
echo "[5/6] Configuring CPU performance settings..."
echo performance | tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor > /dev/null
echo 1 | tee /sys/devices/system/cpu/intel_pstate/no_turbo > /dev/null

echo "✓ CPU performance settings configured"

# Create ITS project directories
echo "[6/6] Creating project directories..."
mkdir -p /root/its/experiments

echo "✓ Project directories created"

echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Reboot the system to apply kernel parameters"
echo "2. Clone ITS repository: git clone https://github.com/vusec/training-solo.git /root/its/experiments"
echo "3. Build PoC: cd /root/its/experiments/pocs/its-exploit && make"
echo "4. Start ITS backend: bash scripts/run_service.sh"
echo ""