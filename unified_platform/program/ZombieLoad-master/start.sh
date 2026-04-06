#!/bin/bash
# 快速启动脚本用于Linux
# 使用方式: ./start.sh [variant] [cpu_id]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_DIR="$SCRIPT_DIR/api_server"

# 默认参数
VARIANT=${1:-"variant2_linux"}
CPU_ID=${2:-0}
PYTHON=${PYTHON:-python3}

echo "========================================="
echo "  ZombieLoad API Server 启动脚本"
echo "========================================="
echo ""
echo "变体: $VARIANT"
echo "CPU ID: $CPU_ID"
echo ""

# 检查Python
if ! command -v $PYTHON &> /dev/null; then
    echo "❌ 错误: 找不到Python ($PYTHON)"
    exit 1
fi

echo "✓ Python: $($PYTHON --version)"
echo ""

# 安装依赖
echo "📦 检查依赖..."
if [ ! -d "$API_DIR/venv" ]; then
    echo "  创建虚拟环境..."
    $PYTHON -m venv "$API_DIR/venv"
fi

# 激活虚拟环境
if [ -f "$API_DIR/venv/bin/activate" ]; then
    source "$API_DIR/venv/bin/activate"
elif [ -f "$API_DIR/venv/Scripts/activate" ]; then
    source "$API_DIR/venv/Scripts/activate"
fi

# 安装/更新依赖
echo "  安装依赖包..."
pip install -q --upgrade pip
pip install -q -r "$API_DIR/requirements.txt"

echo "✓ 依赖已准备就绪"
echo ""

# 编译POC二进制（如果需要）
echo "🔨 检查POC二进制..."
VARIANT_PATH="$SCRIPT_DIR/attacker/$VARIANT"
if [ -z "$(find "$VARIANT_PATH" -name 'leak' -o -name 'leak.exe' 2>/dev/null)" ]; then
    echo "  编译 $VARIANT..."
    cd "$VARIANT_PATH"
    make
    echo "✓ 编译完成"
else
    echo "✓ 二进制已存在"
fi
echo ""

# 启动说明
echo "========================================="
echo "  🚀 启动API服务器"
echo "========================================="
echo ""
echo "Web UI: http://localhost:3030"
echo "API: http://localhost:3030/status"
echo "WebSocket: ws://localhost:3030/attack"
echo ""
echo "按 CTRL+C 停止服务器"
echo ""

# 设置POC根目录
export ZOMBIELOAD_POC_ROOT="$SCRIPT_DIR"

# 启动服务器
cd "$API_DIR"
$PYTHON main.py
