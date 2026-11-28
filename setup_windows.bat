@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ==================================================
echo EduSphere - Windows setup
echo ==================================================

REM Reuse an existing virtual environment when it is valid.
if exist ".venv\Scripts\python.exe" goto INSTALL_PACKAGES

REM Remove an incomplete environment left by an interrupted setup.
if exist ".venv" (
  echo Removing incomplete .venv folder...
  rmdir /s /q ".venv"
)

echo Detecting an installed Python 3.11 or newer...
set "PY_LAUNCHER="

where py >nul 2>&1
if not errorlevel 1 (
  py -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_LAUNCHER=py"
)

if not defined PY_LAUNCHER (
  where python >nul 2>&1
  if not errorlevel 1 (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY_LAUNCHER=python"
  )
)

if not defined PY_LAUNCHER (
  echo.
  echo [ERROR] Python 3.11 or later was not found.
  echo Your computer previously reported Python 3.14, so check that
  echo the Python Launcher or python command is available in PATH.
  echo You can check with: py --version
  echo Or: python --version
  pause
  exit /b 1
)

echo Using installed Python:
%PY_LAUNCHER% --version

echo Creating virtual environment...
%PY_LAUNCHER% -m venv .venv
if errorlevel 1 (
  echo.
  echo [ERROR] Could not create the virtual environment.
  echo Check that Python was installed correctly and try again.
  pause
  exit /b 1
)

:INSTALL_PACKAGES
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] The virtual environment was not created correctly.
  pause
  exit /b 1
)

echo.
echo Updating pip inside the project virtual environment...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo [ERROR] Could not update pip. Check your internet connection.
  pause
  exit /b 1
)

echo.
echo Installing EduSphere dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [ERROR] Package installation failed.
  echo Check your internet connection and the error shown above.
  pause
  exit /b 1
)

echo.
echo Setup complete. Starting EduSphere...
".venv\Scripts\python.exe" -m streamlit run app.py

if errorlevel 1 (
  echo.
  echo [ERROR] EduSphere did not start. Copy the error above when requesting support.
)
pause
