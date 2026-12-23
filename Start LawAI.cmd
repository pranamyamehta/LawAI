@echo off
setlocal EnableExtensions DisableDelayedExpansion
title LawAI
cd /d "%~dp0" || goto failed
echo LawAI - Preparing your local workspace...
set "PYTHONUTF8=1"
set "PY=.lawai\python\Scripts\python.exe"
if exist "%PY%" goto node
call :findpython
if defined BASE goto create
echo LawAI needs 64-bit Python 3.12.
choice /M "Install Python 3.12 with Windows Package Manager"
if errorlevel 2 goto failed
winget install --source winget --exact --id Python.Python.3.12 --scope user
if errorlevel 1 goto failed
call :findpython
if not defined BASE goto failed

:create
"%BASE%" -I -m venv .lawai\python
if errorlevel 1 goto failed

:node
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
call :checknode
if not errorlevel 1 goto run
echo LawAI needs Node.js 22.12 or newer with npm.
choice /M "Install Node.js LTS with Windows Package Manager"
if errorlevel 2 goto failed
winget install --source winget --exact --id OpenJS.NodeJS.LTS
if errorlevel 1 goto failed
set "PATH=%ProgramFiles%\nodejs;%PATH%"
call :checknode
if errorlevel 1 goto failed

:run
"%PY%" -I backend\windows_setup.py
if errorlevel 1 goto failed
"%PY%" -X utf8 backend\windows_start.py
if errorlevel 1 goto failed
exit /b 0

:findpython
set "BASE="
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe" "%LocalAppData%\Python\pythoncore-3.12-64\python.exe") do (
    if exist "%%~P" (
        call :probe "%%~P"
        if defined BASE exit /b 0
    )
)
for /f "delims=" %%P in ('where python.exe 2^>nul ^| findstr /i /v "WindowsApps"') do (
    call :probe "%%P"
    if defined BASE exit /b 0
)
for /f "delims=" %%P in ('py -3.12 -I -c "import sys; print(sys.executable)" 2^>nul') do call :probe "%%P"
exit /b 0

:probe
"%~1" -I -c "import sys; sys.exit(0 if sys.version_info[:2] == (3,12) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "BASE=%~1"
exit /b 0

:checknode
where npm.cmd >nul 2>&1 || exit /b 1
node.exe -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(a>22 || a===22 && b>=12 ? 0 : 1)" >nul 2>&1
exit /b %errorlevel%

:failed
echo.
echo Startup failed. See the message above. If winget is unavailable,
echo install Python 3.12 x64 from python.org and Node.js LTS from nodejs.org.
echo Then double-click Start LawAI.cmd again.
pause
exit /b 1
