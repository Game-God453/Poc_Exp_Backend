#!/bin/bash
# ITS Virtual Machine Quick Setup Script
# This script helps configure a virtual machine for ITS attack execution

set -e

echo "=========================================="
echo "ITS Virtual Machine Environment Setup"
echo "=========================================="
echo ""

# Check if running in a VM
echo "[1/4] Checking virtualization environment..."
if ! grep -q "hypervisor" /proc/cpuinfo; then
    echo "⚠️  WARNING: Not running in a virtual machine!"
    echo "   ITS attacks require a properly configured VM environment."
    echo "   Please run this in QEMU/KVM, VirtualBox, or VMware."
    echo ""
    read -p "Continue anyway? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo "✓ Running in virtual machine: $(grep "hypervisor" /proc/cpuinfo | head -1 | awk '{print $NF}')"
fi

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo "❌ This script must be run with sudo"
    exit 1
fi

# Backup current GRUB config
echo "[2/4] Backing up current GRUB configuration..."
cp /etc/default/grub /etc/default/grub.its-backup
echo "✓ Backup saved to /etc/default/grub.its-backup"

# Configure GRUB for ITS
echo "[3/4] Configuring GRUB parameters for ITS..."
ITS_PARAMS="mitigations=off ibpb=off stibp=off nosmap nosmep nopti nospectre_v2 nospectre_v1 l1tf=off mds=off tsx_async_abort=off ssbd=off intel_iommu=off isolcpus=0 nohz_full=0 rcu_nocbs=0"

# Remove existing ITS params if any
sed -i '/mitigations=off/d' /etc/default/grub

# Add ITS parameters
sed -i "s/GRUB_CMDLINE_LINUX=\"/GRUB_CMDLINE_LINUX=\"$ITS_PARAMS /" /etc/default/grub

echo "✓ GRUB parameters configured"

# Update GRUB
echo "[4/4] Updating GRUB..."
update-grub
echo "✓ GRUB updated"

echo ""
echo "=========================================="
echo "✅ ITS VM Setup Complete!"
echo "=========================================="
echo ""
echo "📋 Next Steps:"
echo "1. Reboot the virtual machine: sudo reboot"
echo "2. After reboot, verify configuration:"
echo "   cat /proc/cmdline | grep mitigations"
echo "3. Clone and setup ITS project:"
echo "   git clone https://github.com/vusec/training-solo.git ~/ITS_project/poc"
echo "   cd ~/ITS_project && sudo bash scripts/setup.sh"
echo ""
echo "⚠️  IMPORTANT: The VM will reboot with security mitigations disabled."
echo "   This is required for ITS research but reduces security."
echo "   Only use this VM for ITS testing!"
echo ""
echo "🔄 After reboot, run: bash ~/ITS_project/scripts/setup.sh"