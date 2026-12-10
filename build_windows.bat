@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Run setup_windows.bat first to install the application dependencies.
  pause
  exit /b 1
)

echo Installing Windows packaging dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 (
  echo [ERROR] Could not install packaging dependencies.
  pause
  exit /b 1
)

echo Building the EduSphere application...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --console ^
  --name EduSphere ^
  --distpath "dist" ^
  --workpath "build\pyinstaller" ^
  --specpath "build\pyinstaller" ^
  --add-data "%CD%\app.py;." ^
  --add-data "%CD%\.streamlit\config.toml;.streamlit" ^
  --collect-submodules school_app ^
  --collect-submodules streamlit.runtime.scriptrunner ^
  --hidden-import pandas ^
  --hidden-import plotly ^
  --hidden-import sqlalchemy ^
  --hidden-import reportlab ^
  --hidden-import PIL ^
  --hidden-import dotenv ^
  --hidden-import openpyxl ^
  --copy-metadata streamlit ^
  --collect-data streamlit ^
  --collect-data reportlab ^
  "windows_launcher.py"
if errorlevel 1 (
  echo [ERROR] Application packaging failed.
  pause
  exit /b 1
)

echo Creating the Windows installer...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "build_installer.ps1"
if errorlevel 1 (
  echo [ERROR] Installer creation failed.
  pause
  exit /b 1
)

echo.
echo Installer created: dist\EduSphere-Setup.exe
pause
