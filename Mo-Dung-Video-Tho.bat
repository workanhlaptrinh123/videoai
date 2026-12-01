@echo off
cd /d "%~dp0"
if not exist "raw-editor\.venv\Scripts\python.exe" goto install
if not exist "raw-editor\node_modules\hyperframes\dist\cli.js" goto install
goto start
:install
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0raw-editor\setup.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)
:start
set PYTHONUTF8=1
"raw-editor\.venv\Scripts\python.exe" "raw-editor\server.py" serve --open
pause
