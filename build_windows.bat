@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo Vidi Print Manager - Python 3.14 Build
echo ========================================
echo.

if not exist requirements.txt goto no_requirements

echo Checking Python 3.14...
py -3.14 -c "import sys; print(sys.version); assert sys.version_info.major == 3 and sys.version_info.minor == 14"
if errorlevel 1 goto no_python

echo.
echo Installing dependencies...
py -3.14 -m pip install --upgrade pip
if errorlevel 1 goto failed
py -3.14 -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto failed

echo.
echo Checking imports...
py -3.14 -c "import PySide6, cv2, numpy, watchdog; print('Core imports OK')"
if errorlevel 1 goto failed

echo.
echo Building application...
py -3.14 -m PyInstaller --noconfirm --clean --windowed --name VidiPrintManager --collect-all cv2 --collect-all PySide6 run_vidi.py
if errorlevel 1 goto failed

echo.
echo BUILD SUCCESSFUL
echo Find the application in dist\VidiPrintManager\VidiPrintManager.exe
pause
exit /b 0

:no_requirements
echo ERROR: requirements.txt not found.
echo Extract the complete ZIP and run this file inside the project folder.
pause
exit /b 1

:no_python
echo ERROR: Python 3.14 was not found by the Python launcher.
echo Run py -0p to check installed Python versions.
pause
exit /b 1

:failed
echo.
echo BUILD FAILED. Take a screenshot of the error above.
pause
exit /b 1
