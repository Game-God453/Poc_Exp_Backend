#!/bin/bash
# ITS Backend Service Launcher Script

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_SERVER_DIR=$(dirname "$SCRIPT_DIR")"/api_server"
LOG_FILE=$(dirname "$SCRIPT_DIR")"/its_service.log"

echo "=========================================="
echo "ITS Attack Service Launcher"
echo "=========================================="
echo "API Server Directory: $API_SERVER_DIR"
echo "Log File: $LOG_FILE"
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Error: python3 not found"
    exit 1
fi

echo "✓ Python version: $(python3 --version)"

# Check requirements installed
cd "$API_SERVER_DIR"

echo ""
echo "Installing/Verifying dependencies..."
if [ -f requirements.txt ]; then
    pip install -q -r requirements.txt
    echo "✓ Dependencies ready"
else
    echo "⚠️  requirements.txt not found in $API_SERVER_DIR; please ensure dependencies are installed manually."
fi

# Load environment variables if .env exists
if [ -f .env ]; then
    echo "✓ Loading environment from .env"
    export $(cat .env | grep -v '^#' | xargs)
fi

# Get configuration
API_HOST="${API_HOST:-0.0.0.0}"
API_PORT="${API_PORT:-3032}"
LOG_LEVEL="${LOG_LEVEL:-info}"

echo ""
echo "Configuration:"
echo "  API Host: $API_HOST"
echo "  API Port: $API_PORT"
echo "  Log Level: $LOG_LEVEL"
echo "  Processor Arch: ${PROCESSOR_ARCH:-intel_11_gen}"
echo "  CPU Core: ${CPU_CORE:-0}"
echo ""

# Start service
echo "Starting ITS Attack Service..."
echo "Access at: http://$API_HOST:$API_PORT"
echo "WebSocket at: ws://$API_HOST:$API_PORT/attack"
echo ""
echo "Logging to: $LOG_FILE"
echo "=========================================="
echo ""

# Allow optional reload in development via ENV variable DEV_RELOAD=true
if [ "${DEV_RELOAD:-false}" = "true" ]; then
    RELOAD_FLAG="--reload"
else
    RELOAD_FLAG=""
fi

python3 -m uvicorn main:app \
    --host "$API_HOST" \
    --port "$API_PORT" \
    --log-level "$LOG_LEVEL" \
    $RELOAD_FLAG \
    2>&1 | tee -a "$LOG_FILE"