@echo off
setlocal
REM Always run from this script's own folder, not the caller's working directory.
cd /d "%~dp0"

echo ========================================
echo       Vidi Print Manager - Build
echo ========================================
echo.

if not exist "requirements.txt" (
  echo ERROR: requirements.txt was not found.
  echo Please extract the complete GitHub ZIP and run this file from the project folder.
  pause
  exit /b 1
)

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3.12"
) else (
  set "PY=python"
)

%PY% -c "import sys; print('Python:', sys.version); assert sys.version_info[:2] == (3,12), 'Please install Python 3.12 (64-bit) and run this script again.'"
if errorlevel 1 (
  echo.
  echo Python 3.12 (64-bit) is required for this build configuration.
  echo Install it from https://www.python.org/downloads/release/python-31210/
  pause
  exit /b 1
)

echo.
echo Installing project dependencies...
%PY% -m pip install --upgrade pip
if errorlevel 1 goto :failed
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo Building Windows application...
%PY% -m PyInstaller --noconfirm --clean --windowed --name VidiPrintManager --collect-all cv2 --collect-all PySide6 run_vidi.py
if errorlevel 1 goto :failed

echo.
echo BUILD SUCCESSFUL
echo Output: %~dp0dist\VidiPrintManager\VidiPrintManager.exe
pause
exit /b 0

:failed
echo.
echo BUILD FAILED. Read the error above and share a screenshot.
pause
exit /b 1
