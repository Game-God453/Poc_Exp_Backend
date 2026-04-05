#!/bin/bash
# GhostRace Environment Verification Script

echo "=========================================="
echo "GhostRace Environment Verification"
echo "=========================================="
echo ""

PASSED=0
TOTAL=0

check_item() {
    local name="$1"
    local command="$2"
    local expected="$3"

    ((TOTAL++))
    echo -n "[$TOTAL] $name: "

    if eval "$command" 2>/dev/null | grep -q "$expected"; then
        echo "✅ PASS"
        ((PASSED++))
    else
        echo "❌ FAIL"
    fi
}

echo "Virtualization Environment:"
check_item "Running in VM" "grep -c hypervisor /proc/cpuinfo" "1"

echo ""
echo "Kernel Parameters:"
check_item "Mitigations disabled" "cat /proc/cmdline" "mitigations=off"
check_item "SMEP disabled" "cat /proc/cmdline" "nosmep"
check_item "SMAP disabled" "cat /proc/cmdline" "nosmap"
check_item "CPU isolation" "cat /proc/cmdline" "isolcpus"

echo ""
echo "Hardware Access:"
if sudo rdmsr 0x1a0 &>/dev/null; then
    echo "[5] MSR access: ✅ PASS"
    ((PASSED++))
else
    echo "[5] MSR access: ❌ FAIL"
fi
((TOTAL++))

echo ""
echo "Performance Settings:"
if [ -d "/sys/devices/system/cpu/cpu0/cpufreq" ]; then
    governor=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)
    if [ "$governor" = "performance" ]; then
        echo "[6] CPU governor: ✅ PASS (performance)"
        ((PASSED++))
    else
        echo "[6] CPU governor: ⚠️  WARNING (current: $governor, recommended: performance)"
    fi
else
    echo "[6] CPU governor: ⚠️  N/A (no cpufreq support)"
fi
((TOTAL++))

echo ""
echo "Memory Configuration:"
if [ -d "/sys/kernel/mm/hugepages" ]; then
    hugepages=$(cat /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages)
    if [ "$hugepages" -gt 0 ]; then
        echo "[7] Huge pages: ✅ PASS ($hugepages available)"
        ((PASSED++))
    else
        echo "[7] Huge pages: ⚠️  WARNING (0 available, consider enabling)"
    fi
else
    echo "[7] Huge pages: ⚠️  N/A"
fi
((TOTAL++))

echo ""
echo "=========================================="
echo "Verification Summary: $PASSED/$TOTAL checks passed"
echo "=========================================="

if [ $PASSED -eq $TOTAL ]; then
    echo "🎉 Environment is fully configured for GhostRace attacks!"
    echo ""
    echo "Next steps:"
    echo "1. cd ~/ghostrace/src_poc"
    echo "2. make && sudo ./src"
    echo "3. Start backend: bash scripts/run_service.sh"
elif [ $PASSED -ge 4 ]; then
    echo "⚠️  Environment is mostly ready, but some optimizations recommended."
else
    echo "❌ Environment needs configuration. Please run:" 
    echo "   sudo bash scripts/vm_setup.sh && sudo reboot"
fi

echo ""
echo "For detailed setup instructions, see: README.md"
