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
echo Preparing pip...
py -3.14 -m ensurepip --upgrade
if errorlevel 1 (
  echo ensurepip could not install pip. Please repair Python 3.14 using its installer and enable pip.
  goto failed
)
py -3.14 -m pip --version
if errorlevel 1 goto failed

echo.
echo Creating isolated project environment...
if not exist ".venv\Scripts\python.exe" py -3.14 -m venv .venv
if errorlevel 1 goto failed

echo.
echo Upgrading pip in project environment...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed

echo.
echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo Checking imports...
".venv\Scripts\python.exe" -c "import PySide6, cv2, numpy, watchdog, fastapi, uvicorn, qrcode, multipart; print('Core imports OK')"
if errorlevel 1 goto failed

echo.
echo Building Windows application...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name VidiPrintManager --collect-all cv2 --collect-all PySide6 --collect-all pymupdf --collect-all fastapi --collect-all starlette --collect-all uvicorn --collect-all qrcode --collect-all multipart run_vidi.py
if errorlevel 1 goto failed

echo.
echo BUILD SUCCESSFUL
echo Find the application in dist\VidiPrintManager\VidiPrintManager.exe
pause
exit /b 0

:no_requirements
echo ERROR: requirements.txt not found. Extract the complete ZIP first.
pause
exit /b 1

:no_python
echo ERROR: Python 3.14 was not found. Check with: py -0p
pause
exit /b 1

:failed
echo.
echo BUILD FAILED. Share a screenshot of the error above.
pause
exit /b 1
