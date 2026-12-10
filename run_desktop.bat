@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found.
    echo Run setup_desktop_windows.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" desktop_app.py %*
if errorlevel 1 pause
