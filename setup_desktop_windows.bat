@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3.11 or newer is required.
        pause
        exit /b 1
    )
    python -m venv .venv
) else (
    py -3 -m venv .venv
)
if errorlevel 1 (
    echo Could not create the virtual environment.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo Python 3.11 or newer is required.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo Could not upgrade pip.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt
if errorlevel 1 (
    echo Desktop dependencies could not be installed.
    pause
    exit /b 1
)

echo Desktop environment is ready. Run run_desktop.bat.
pause
