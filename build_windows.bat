@echo off
setlocal
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --windowed --name VidiPrintManager --collect-all cv2 --collect-all PySide6 -m vidi_print_manager
echo Build output is in dist\VidiPrintManager\
pause
