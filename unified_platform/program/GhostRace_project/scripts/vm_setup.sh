#!/bin/bash
# GhostRace Virtual Machine Quick Setup Script

set -e

echo "=========================================="
echo "GhostRace Virtual Machine Environment Setup"
echo "=========================================="
echo ""

echo "[1/4] Checking virtualization environment..."
if ! grep -q "hypervisor" /proc/cpuinfo; then
    echo "⚠️  WARNING: Not running in a virtual machine!"
    echo "   GhostRace attacks require a properly configured VM environment."
    read -p "Continue anyway? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo "✓ Running in virtual machine: $(grep "hypervisor" /proc/cpuinfo | head -1 | awk '{print $NF}')"
fi

if [ "$EUID" -ne 0 ]; then
    echo "❌ This script must be run with sudo"
    exit 1
fi

echo "[2/4] Backing up current GRUB configuration..."
cp /etc/default/grub /etc/default/grub.ghostrace-backup
echo "✓ Backup saved to /etc/default/grub.ghostrace-backup"

echo "[3/4] Configuring GRUB parameters for GhostRace..."
GHOST_PARAMS="mitigations=off nosmap nosmep nopti nospectre_v2 nospectre_v1 l1tf=off mds=off tsx_async_abort=off ssbd=off intel_iommu=off isolcpus=0 nohz_full=0 rcu_nocbs=0"

sed -i '/mitigations=off/d' /etc/default/grub
sed -i "s/GRUB_CMDLINE_LINUX=\"/GRUB_CMDLINE_LINUX=\"$GHOST_PARAMS /" /etc/default/grub

echo "✓ GRUB parameters configured"

echo "[4/4] Updating GRUB..."
update-grub
echo "✓ GRUB updated"

echo ""
echo "✅ GhostRace VM Setup Complete!"
echo ""
echo "Next Steps:"
echo "1. Reboot the virtual machine: sudo reboot"
echo "2. After reboot, verify configuration: cat /proc/cmdline | grep mitigations"
echo "3. Clone and setup GhostRace project: git clone https://github.com/vusec/ghostrace.git ~/ghostrace"
echo "4. Run: sudo bash ~/ghostrace/scripts/setup.sh"

echo "⚠️  IMPORTANT: The VM will reboot with security mitigations disabled."
