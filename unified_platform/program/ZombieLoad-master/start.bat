@echo off
REM 快速启动脚本用于Windows
REM 使用方式: start.bat [python路径]

setlocal enabledelayedexpansion

echo ===============================================
echo   ZombieLoad API Server 启动脚本 (Windows)
echo ===============================================
echo.

REM 配置
set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%api_server"
set "PYTHON=%1"

if "!PYTHON!"=="" (
    set "PYTHON=python"
)

REM 检查Python
echo 检查Python...
!PYTHON! --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 错误: 找不到Python环境
    echo.
    echo 请确保已安装Python 3.8或更高版本
    echo 或者手动指定Python路径: start.bat C:\Python\python.exe
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('!PYTHON! --version') do set "PYTHON_VERSION=%%i"
echo ✓ !PYTHON_VERSION!
echo.

REM 检查是否为管理员（某些变体需要）
net session >nul 2>&1
if errorlevel 1 (
    echo ⚠️  警告: 请以管理员身份运行此脚本（Variant3 需要）
    echo.
)

REM 安装依赖
echo 📦 检查Python依赖...
if not exist "!API_DIR!\venv" (
    echo    创建虚拟环境...
    !PYTHON! -m venv "!API_DIR!\venv"
)

call "!API_DIR!\venv\Scripts\activate.bat"

echo    安装依赖...
pip install -q --upgrade pip setuptools wheel
pip install -q -r "!API_DIR!\requirements.txt"

if errorlevel 1 (
    echo ❌ 依赖安装失败
    pause
    exit /b 1
)

echo ✓ 依赖已准备就绪
echo.

REM 编译POC二进制（Windows Variant3）
echo 🔨 检查POC二进制...
if not exist "!SCRIPT_DIR!attacker\variant3_windows\leak.exe" (
    echo    编译 variant3_windows...
    pushd "!SCRIPT_DIR!attacker\variant3_windows"
    call make.bat
    if errorlevel 1 (
        echo ❌ 编译失败
        popd
        pause
        exit /b 1
    )
    popd
    echo ✓ 编译完成
) else (
    echo ✓ 二进制已存在
)
echo.

REM 启动说明
echo ===============================================
echo   🚀 启动API服务器
echo ===============================================
echo.
echo Web UI:  http://localhost:3030
echo API:     http://localhost:3030/status
echo WebSocket: ws://localhost:3030/attack
echo.
echo 按 CTRL+C 停止服务器
echo.

REM 设置环境变量并启动
set "ZOMBIELOAD_POC_ROOT=!SCRIPT_DIR!"
set "PYTHONUNBUFFERED=1"

cd /d "!API_DIR!"
!PYTHON! main.py

pause
