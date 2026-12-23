@echo off
setlocal
cd /d "%~dp0"
set "PY=backend\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Creating the Windows Python environment...
    py -3.12 -m venv backend\.venv
    if errorlevel 1 (
        echo Install 64-bit Python 3.12 with the Python launcher, then reopen VS Code.
        exit /b 1
    )
)
if /i "%~1"=="stop" goto run
if not exist "backend\.venv\.windows-ready" goto install
if /i "%~1"=="install" goto install
if not exist "frontend\node_modules\vite\bin\vite.js" goto install
goto run

:install
where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo Install Node.js 22.12 or newer with npm, then reopen VS Code.
    exit /b 1
)
"%PY%" -m pip install -r backend\requirements-windows.txt
if errorlevel 1 exit /b 1
call npm.cmd ci --prefix frontend
if errorlevel 1 exit /b 1
echo ready>backend\.venv\.windows-ready
if /i "%~1"=="install" exit /b 0

:run
"%PY%" backend\windows_start.py %*
exit /b %errorlevel%
