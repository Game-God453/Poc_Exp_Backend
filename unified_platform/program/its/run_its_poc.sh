#!/bin/bash
# run_its_poc.sh: 一键运行 ITS 项目核心流程
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ITS_RUN_SCRIPT="$BASE_DIR/poc/training-solo/pocs/its-exploit/run.sh"
RESULT_LOG="$BASE_DIR/its_poc_result.log"

ATTACK_TYPE="${1:-leak_dummy}"
ARCH_ENV="${ARCH_ENV:-INTEL_11_GEN}"
ITS_SUDO_PWD="${ITS_SUDO_PWD:-}"

sudo_run() {
    if [ -n "$ITS_SUDO_PWD" ]; then
        printf '%s\n' "$ITS_SUDO_PWD" | sudo -S -p '' "$@"
    else
        sudo -n "$@"
    fi
}

echo "[1/2] 检查 ITS 目录..."
if [ ! -f "$ITS_RUN_SCRIPT" ]; then
    echo "ERROR: run.sh 不存在: $ITS_RUN_SCRIPT"
    exit 1
fi

chmod +x "$ITS_RUN_SCRIPT"  # 自动加执行权限

echo "### environment_build ###"
echo "[2/2] 运行 ITS PoC (${ATTACK_TYPE})..."
echo "### attack_preparation ###"

export ARCH_ENV ITS_RUN_SCRIPT ATTACK_TYPE ITS_SUDO_PWD

# 使用 sudo 运行 user PoC；若提供了 ITS_SUDO_PWD，则通过 stdin 注入密码。
sudo_run -u yc env ARCH="${ARCH_ENV}" "$ITS_RUN_SCRIPT" -p "${ATTACK_TYPE}"

echo "执行完毕！日志: $RESULT_LOG"
