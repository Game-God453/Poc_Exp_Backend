#!/bin/bash
# ITS Environment Verification Script
# Checks if the system is properly configured for ITS attack execution

echo "=========================================="
echo "ITS Environment Verification"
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

# Check if running in VM
echo "Virtualization Environment:"
check_item "Running in VM" "grep -c hypervisor /proc/cpuinfo" "1"

# Check kernel parameters
echo ""
echo "Kernel Parameters:"
check_item "Mitigations disabled" "cat /proc/cmdline" "mitigations=off"
check_item "IBPB disabled" "cat /proc/cmdline" "ibpb=off"
check_item "STIBP disabled" "cat /proc/cmdline" "stibp=off"
check_item "SMEP disabled" "cat /proc/cmdline" "nosmep"
check_item "SMAP disabled" "cat /proc/cmdline" "nosmap"
check_item "CPU isolation" "cat /proc/cmdline" "isolcpus"

# Check MSR access
echo ""
echo "Hardware Access:"
if sudo rdmsr 0x1a0 &>/dev/null; then
    echo "[7] MSR access: ✅ PASS"
    ((PASSED++))
else
    echo "[7] MSR access: ❌ FAIL"
fi
((TOTAL++))

# Check CPU frequency scaling
echo ""
echo "Performance Settings:"
if [ -d "/sys/devices/system/cpu/cpu0/cpufreq" ]; then
    governor=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)
    if [ "$governor" = "performance" ]; then
        echo "[8] CPU governor: ✅ PASS (performance)"
        ((PASSED++))
    else
        echo "[8] CPU governor: ⚠️  WARNING (current: $governor, recommended: performance)"
    fi
else
    echo "[8] CPU governor: ⚠️  N/A (no cpufreq support)"
fi
((TOTAL++))

# Check hugepages
echo ""
echo "Memory Configuration:"
if [ -d "/sys/kernel/mm/hugepages" ]; then
    hugepages=$(cat /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages)
    if [ "$hugepages" -gt 0 ]; then
        echo "[9] Huge pages: ✅ PASS ($hugepages available)"
        ((PASSED++))
    else
        echo "[9] Huge pages: ⚠️  WARNING (0 available, consider enabling)"
    fi
else
    echo "[9] Huge pages: ⚠️  N/A"
fi
((TOTAL++))

# Summary
echo ""
echo "=========================================="
echo "Verification Summary: $PASSED/$TOTAL checks passed"
echo "=========================================="

if [ $PASSED -eq $TOTAL ]; then
    echo "🎉 Environment is fully configured for ITS attacks!"
    echo ""
    echo "Next steps:"
    echo "1. cd ~/ITS_project/api_server"
    echo "2. python main.py"
    echo "3. Open browser to http://localhost:3032"
elif [ $PASSED -ge 6 ]; then
    echo "⚠️  Environment is mostly ready, but some optimizations recommended."
    echo "   ITS attacks may work but with reduced stability/performance."
else
    echo "❌ Environment needs configuration. Please run:"
    echo "   sudo bash scripts/setup.sh && sudo reboot"
fi

echo ""
echo "For detailed setup instructions, see: ITS_Report.md"

# Check run_its_poc.sh presence
echo "\nChecking helper scripts..."
if [ -f "$(dirname "$0")/../run_its_poc.sh" ]; then
    echo "✓ run_its_poc.sh present"
else
    echo "⚠️  run_its_poc.sh missing in project root"
fi