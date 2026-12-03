@echo off
setlocal
REM Run from this script's folder.
cd /d "%~dp0"

echo ========================================
echo       Vidi Print Manager - Python 3.14
echo ========================================
echo.

if not exist "requirements.txt" (
  echo ERROR: requirements.txt was not found.
  echo Extract the complete GitHub ZIP, then run this file from the project folder.
  pause
  exit /b 1
)

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3.14"
) else (
  set "PY=python"
)

%PY% -c "import sys; print('Python:', sys.version); assert sys.version_info[:2] == (3,14), 'Python 3.14 is required.'"
if errorlevel 1 (
  echo.
  echo Python 3.14 (64-bit) was not found.
  echo Check installation with: py -0p
  pause
  exit /b 1
)

echo.
echo Installing dependencies for Python 3.14...
%PY% -m pip install --upgrade pip
if errorlevel 1 goto :failed
%PY% -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo Checking application imports...
%PY% -c "import PySide6, cv2, numpy, watchdog; print('Core imports OK')"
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
echo BUILD FAILED. Copy the full error text or share a screenshot.
pause
exit /b 1
