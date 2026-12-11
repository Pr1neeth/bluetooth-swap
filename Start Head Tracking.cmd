@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Run setup.cmd first to install the head-tracking dependencies.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "app.py" %*
