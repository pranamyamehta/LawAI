@echo off
setlocal
cd /d "%~dp0"
set "PY=backend\.venv\Scripts\python.exe"
if exist "%PY%" goto ready
echo Looking for 64-bit Python 3.12...
set "CHECK=import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32 else 1)"
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe" "%LocalAppData%\Python\pythoncore-3.12-64\python.exe") do (
    if exist "%%~P" (
        "%%~P" -I -c "%CHECK%" >nul 2>&1
        if not errorlevel 1 (
            set "BASE=%%~P"
            goto create
        )
    )
)
py -3.12 -I -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto launcher
python.exe -I -c "%CHECK%" >nul 2>&1
if not errorlevel 1 (
    set "BASE=python.exe"
    goto create
)
echo No compatible Python found. In PowerShell run:
echo   winget install -e --id Python.Python.3.12
echo Then reopen VS Code and run .\start.cmd
exit /b 1

:launcher
py -3.12 -m venv backend\.venv
if errorlevel 1 exit /b 1
goto ready

:create
"%BASE%" -m venv backend\.venv
if errorlevel 1 exit /b 1

:ready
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
