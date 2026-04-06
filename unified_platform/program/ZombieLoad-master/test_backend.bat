@echo off
chcp 65001 >nul
cls

echo.
echo ==========================================
echo ZombieLoad Backend Service Test
echo Windows Variant3 Demonstration
echo ==========================================
echo.
echo This script will test your backend deployment step by step.
echo Press any key to continue at each step.
echo.

setlocal enabledelayedexpansion

REM 获取脚本所在目录
set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%api_server"

REM 颜色定义（可选）
set "PASS=[PASS]"
set "FAIL=[FAIL]"
set "INFO=[INFO]"

echo.
echo ==========================================
echo   ZombieLoad 后端服务测试
echo ==========================================
echo.
echo 脚本位置: %SCRIPT_DIR%
echo API目录: %API_DIR%
echo.

REM ==========================================
REM 第1步: 检查文件结构
REM ==========================================
echo.
echo [第1步] 检查后端文件结构
echo.
echo 检查以下文件是否存在...
echo.

set "all_exist=true"

if exist "%API_DIR%\main.py" (
    echo [PASS] Found: api_server\main.py
) else (
    echo [FAIL] Missing: api_server\main.py
    set "all_exist=false"
)

if exist "%API_DIR%\index.html" (
    echo [PASS] Found: api_server\index.html
) else (
    echo [FAIL] Missing: api_server\index.html
    set "all_exist=false"
)

if exist "%API_DIR%\client.py" (
    echo [PASS] Found: api_server\client.py
) else (
    echo [FAIL] Missing: api_server\client.py
    set "all_exist=false"
)

if exist "%API_DIR%\requirements.txt" (
    echo [PASS] Found: api_server\requirements.txt
) else (
    echo [FAIL] Missing: api_server\requirements.txt
    set "all_exist=false"
)

if exist "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe" (
    echo [PASS] Found: attacker\variant3_windows\leak.exe
) else (
    echo [INFO] Not found: attacker\variant3_windows\leak.exe
    echo        (This is normal if you haven't compiled yet)
)

echo.
if "!all_exist!"=="true" (
    echo [SUCCESS] All required backend files exist!
) else (
    echo [WARNING] Some files are missing, please check.
)

echo.
echo Press any key to continue to Step 2...
pause >nul

echo.
echo ==========================================
echo Step 2: Check Python Environment
echo ==========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo %FAIL% 未找到Python
    echo [FAIL] Python not found
    echo Please install Python 3.8 or higher
    pause
    exit /b 1
)

echo [PASS] Python found:
python --version
echo.

if exist "%API_DIR%\venv" (
    echo [PASS] Virtual environment exists: %API_DIR%\venv
) else (
    echo [INFO] Virtual environment doesn't exist yet
    echo        (This is normal, start.bat will create it automatically)
)

echo.
echo Press any key to continue to Step 3...
pause >nul

echo.
echo ==========================================
echo Step 3: API Service Configuration
echo ==========================================
echo.
echo The service will listen on these endpoints:
echo.
echo   Web UI:      http://localhost:3030
echo   HTTP API:    http://localhost:3030/status
echo   WebSocket:   ws://localhost:3030/attack
echo.
echo Supported attack variants:
echo   - variant3_windows (recommended)
echo   - variant1_linux
echo   - variant2_linux
echo   - variant4_linux
echo.
echo Default settings:
echo   - Port: 3030
echo   - Host: 0.0.0.0 (accessible locally and remotely)
echo   - Concurrent connections: Unlimited

echo 按任意键继续下一步...
pause >nul

REM =Press any key to continue to Step 4...
pause >nul

echo.
echo ==========================================
echo Step 4: Check/Compile POC Binary
echo ==========================================
echo.

if exist "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe" (
    echo [PASS] leak.exe already exists
    echo.
    echo File info:
    dir "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe"
) else (
    echo [INFO] leak.exe not found, compilation needed
    echo.
    echo Compile commands:
    echo   cd attacker\variant3_windows
    echo   make.bat
    echo.
    echo Compile nowile_choice!"=="Y" (
        echo.
        echo 开始编译...
        cd /d "%SCRIPT_DIR%\attacker\variant3_windows"
        call make.bat
        cd /dStarting compilation...
        cd /d "%SCRIPT_DIR%\attacker\variant3_windows"
        call make.bat
        cd /d "%SCRIPT_DIR%"
        
        if exist "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe" (
            echo [SUCCESS] Compilation completed!
        ) else (
            echo [FAIL] Compilation failed, please check the error messages
            pause
            exit /b 1
        )
    ) else (
        echo [INFO] Skipping compilation, you can compile manually later
    )
)

echo.
echo Press any key to continue to Step 5...
pause >nul

echo.
echo ==========================================
echo Step 5: Check Administrator Privileges
echo ==========================================>&1
if errorlevel 1 (
    echo ! 警告：未以管理员身份运行
    echo.
    echo Variant3 需要管理员权限来创建内存映射
    echo.
    echo [WARNING] Not running as administrator
    echo.
    echo Variant3 requires administrator privileges to create memory mappings
    echo.
    echo Please start using one of these methods:
    echo   1. Right-click on start.bat
    echo   2. Select "Run as administrator"
    echo.
    echo Or execute in administrator CMD/PowerShell:
    echo   cd /d "!SCRIPT_DIR!"
    echo   start.bat
    echo.
) else (
    echo [PASS] Running as administrator
)

echo.
echo Press any key to continue to Step 6...
pause >nul

echo.
echo ==========================================
echo Step 6: Check Windows Security Settings
echo ==========================================
echo.

echo Checking Memory Integrity (Kernel Isolation) statusell -Command "Get-SpeculationControlSettings -ErrorAction SilentlyContinue | Select-Object -ExpandProperty MDSHardwareVulnerable"') do (
    set "mds_status=%%i"
)

for /f "tokens=*" %%i in ('powershell -Command "Get-SpeculationControlSettings -ErrorAction SilentlyContinue | Select-Object -ExpandProperty MDSHardwareVulnerable"') do (
    set "mds_status=%%i"
)

if "!mds_status!"=="False" (
    echo [WARNING] Your CPU has MDS protection
    echo   MDSHardwareVulnerable: False
    echo.
    echo   This means:
    echo   - Your CPU is protected against ZombieLoad
    echo   - Attack will still run but with less data leakage
    echo   - Output will show noise instead of clear peaks
    echo.
) else if "!mds_status!"=="True" (
    echo [PASS] Your CPU is vulnerable to MDS exploits
    echo   MDSHardwareVulnerable: True
    echo.
    echo   This means:
    echo   - Your CPU is susceptible to ZombieLoad
    echo   - Attack should successfully leak data
    echo   - Histogram will show clear character peaks
    echo.
) else (
    echo [INFO] Unable to determine protection status
    echo        (This is normal if not running as administrator)
)

echo For detailed check, execute in PowerShell:
echo   Get-SpeculationControlSettings
echo.

echo Press any key to continue...
pause >nul

echo.
echo ==========================================
echo Step 7: Launch Backend Service
echo ==========================================
echo.
echo ==========================================
echo Ready to start the backend service!
echo ==========================================
echo.
echo You have the following options:
echo.
echo [Option 1] Automatic launch (recommended)
echo   In administrator CMD/PowerShell:
echo     cd /d "%SCRIPT_DIR%"
echo     start.bat
echo.
echo [Option 2] Manual launch
echo   In administrator CMD/PowerShell:
echo     cd /d "%SCRIPT_DIR%\api_server"
echo     pip install -r requirements.txt
echo     python main.py
echo.
echo [Option 3] Docker container (recommended)
echo   Execute:
echo     cd /d "%SCRIPT_DIR%"
echo     docker-compose up --build -d
echo.
echo After startup:
echo   1. Open browser to http://localhost:3030
echo   2. Select Variant3 and CPU core
echo   3. Click "Start Attack" button
echo.
echo ==========================================
echo.

echo Start service now? (Y/N)
set /p start_choice=

if /i "!start_choice!"=="Y" (
    echo.
    echo Starting...
    echo.
    cd /d "%SCRIPT_DIR%"
    call start.bat
) else (
    echo.
    echo OK, you can execute manually later:
