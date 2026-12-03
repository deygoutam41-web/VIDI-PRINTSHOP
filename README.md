# Vidi Print Manager

Independent Windows desktop print workstation for print and Xerox shops.

## First milestone
- Local watched inbox for PDFs and images saved from WhatsApp Desktop.
- Manual file selection.
- Image preview with automatic page-edge detection and perspective correction.
- Windows installed-printer discovery.
- Operator-confirmed printing through the Windows print handler.
- SQLite local job history.

## Requirements
- Windows 10/11 64-bit
- Python 3.12 (64-bit) for the current build script
- Printers installed in Windows

## Build the Windows application
1. Download the repository using **Code → Download ZIP**.
2. Extract the ZIP completely to a normal folder, for example `C:\\Vidi-Printshop`.
3. Install Python 3.12 (64-bit) from https://www.python.org/downloads/release/python-31210/ . During setup, enable the Python launcher (`py`).
4. Open the extracted folder and double-click `build_windows.bat`.
5. The script changes to its own directory, installs dependencies, and builds the app.
6. Find the executable at `dist\\VidiPrintManager\\VidiPrintManager.exe`.

Do not run the batch file from a ZIP preview. Extract the full project first. The build script checks that `requirements.txt` exists and uses `py -3.12` so it does not accidentally use another Python installation.

## WhatsApp workflow status
The first version watches a local Inbox folder. Save/download customer documents from WhatsApp Desktop into `Documents\\Vidi Print Manager\\Inbox` and they appear in the app. Direct QR account linking and automatic media retrieval are not implemented yet. A production connection should use the official WhatsApp Business Platform Cloud API, approved Embedded Signup/Coexistence where eligible, verified webhooks, and secure media retrieval. Do not automate WhatsApp Web sessions or scrape session cookies.

## Limitations
Printer settings such as paper size, duplex, colour mode and copies are driver-specific. The current foundation opens the OS print handler; verify settings in the driver dialog. Automatic crop can fail on low-contrast or cluttered photos; inspect corrected previews. The original file is never overwritten. This is an early development build and has not yet been validated on the shop's specific printer models.
