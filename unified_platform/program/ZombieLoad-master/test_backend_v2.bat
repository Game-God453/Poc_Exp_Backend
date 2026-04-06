@echo off
chcp 65001 >nul
cls

echo.
echo ==========================================
echo ZombieLoad Backend Service Test Script
echo Windows Variant3 Demonstration
echo ==========================================
echo.
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "API_DIR=%SCRIPT_DIR%api_server"

echo Script location: %SCRIPT_DIR%
echo API directory: %API_DIR%
echo.
echo.

REM STEP 1
echo.
echo ==========================================
echo STEP 1: Check Backend File Structure
echo ==========================================
echo.
echo Checking if the following files exist...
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
    echo        ^(Normal if not compiled yet^)
)

echo.
if "!all_exist!"=="true" (
    echo [SUCCESS] All required backend files exist!
) else (
    echo [WARNING] Some files missing - this may be normal
)

echo.
echo Press any key to continue to Step 2...
pause >nul

REM STEP 2
echo.
echo ==========================================
echo STEP 2: Check Python Environment
echo ==========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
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
    echo [INFO] Virtual environment doesn't exist
    echo        ^(Normal, will be created by start.bat^)
)

echo.
echo Press any key to continue to Step 3...
pause >nul

REM STEP 3
echo.
echo ==========================================
echo STEP 3: API Service Configuration
echo ==========================================
echo.
echo Service will listen on these endpoints:
echo.
echo   Web UI:      http://localhost:3030
echo   HTTP API:    http://localhost:3030/status
echo   WebSocket:   ws://localhost:3030/attack
echo.
echo Supported attack variants:
echo   - variant3_windows ^(recommended^)
echo   - variant1_linux
echo   - variant2_linux
echo   - variant4_linux
echo.

echo Press any key to continue to Step 4...
pause >nul

REM STEP 4
echo.
echo ==========================================
echo STEP 4: Check POC Binary
echo ==========================================
echo.

if exist "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe" (
    echo [PASS] leak.exe already exists
    echo.
    dir "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe"
) else (
    echo [INFO] leak.exe not found
    echo.
    echo To compile:
    echo   cd attacker\variant3_windows
    echo   make.bat
    echo.
    echo Compile now? ^(Y/N^)
    set /p compile_choice=
    
    if /i "!compile_choice!"=="Y" (
        echo.
        echo Starting compilation...
        cd /d "%SCRIPT_DIR%\attacker\variant3_windows"
        call make.bat
        cd /d "%SCRIPT_DIR%"
        
        if exist "%SCRIPT_DIR%\attacker\variant3_windows\leak.exe" (
            echo [SUCCESS] Compilation complete!
        ) else (
            echo [FAIL] Compilation failed
            pause
            exit /b 1
        )
    ) else (
        echo [INFO] Skipping compilation
    )
)

echo.
echo Press any key to continue to Step 5...
pause >nul

REM STEP 5
echo.
echo ==========================================
echo STEP 5: Check Administrator Privileges
echo ==========================================
echo.

net session >nul 2>&1
if errorlevel 1 (
    echo [WARNING] Not running as administrator
    echo.
    echo Variant3 needs admin privileges for memory mapping
    echo Please right-click and select "Run as administrator"
    echo.
) else (
    echo [PASS] Running as administrator
)

echo.
echo Press any key to continue to Step 6...
pause >nul

REM STEP 6
echo.
echo ==========================================
echo STEP 6: Check Security Settings
echo ==========================================
echo.
echo Checking hardware vulnerability status...
echo.

for /f "tokens=*" %%i in ('powershell -Command "Get-SpeculationControlSettings -ErrorAction SilentlyContinue 2^>$null | Select-Object -ExpandProperty MDSHardwareVulnerable" 2^>nul') do (
    set "mds_status=%%i"
)

if "!mds_status!"=="False" (
    echo [INFO] Your CPU has MDS protection
    echo        ^(CPU is protected, not vulnerable^)
) else if "!mds_status!"=="True" (
    echo [PASS] Your CPU is vulnerable to MDS
    echo        ^(This is expected for older CPUs^)
) else (
    echo [INFO] Protection status: Unknown
)

echo.
echo Press any key to continue to final step...
pause >nul

REM FINAL STEP
echo.
echo ==========================================
echo STEP 7: Ready to Launch Backend
echo ==========================================
echo.
echo Options:
echo.
echo [1] Automatic launch (recommended)
echo     cd /d "%SCRIPT_DIR%"
echo     start.bat
echo.
echo [2] Manual launch
echo     cd /d "%SCRIPT_DIR%\api_server"
echo     pip install -r requirements.txt
echo     python main.py
echo.
echo [3] Docker launch
echo     cd /d "%SCRIPT_DIR%"
echo     docker-compose up --build -d
echo.
echo After launch:
echo   Open: http://localhost:3030
echo   Select: Variant3, CPU core
echo   Click: Start Attack button
echo.
echo ==========================================
echo.

echo Launch service now? ^(Y/N^)
set /p start_choice=

if /i "!start_choice!"=="Y" (
    echo.
    echo Launching...
    echo.
    cd /d "%SCRIPT_DIR%"
    call start.bat
) else (
    echo.
    echo You can launch manually later:
    echo   cd /d "%SCRIPT_DIR%"
    echo   start.bat
    echo.
    pause
)

endlocal
