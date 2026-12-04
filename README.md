# Vidi Print Manager

Independent Windows desktop print workstation for print and Xerox shops.

## First milestone
- Local watched inbox for PDFs and images saved from WhatsApp Desktop.
- Optional WhatsApp Business Cloud API relay client for automatic incoming image/PDF intake after Meta Coexistence onboarding.\n- Optional WhatsApp Business Cloud API relay client for automatic incoming image/PDF intake after Meta Coexistence onboarding.
- Manual file selection.
- Image preview with automatic page-edge detection and perspective correction.
- Windows installed-printer discovery.
- Operator-confirmed printing through the Windows print handler.
- SQLite local job history.

## Requirements
- Windows 10/11 64-bit
- Python 3.14 (64-bit)
- Printers installed in Windows

## Build the Windows application

A GitHub Actions workflow is included at Actions → Build Windows EXE. Run it manually or push a change to the desktop source files; download the `VidiPrintManager-Windows` artifact from a successful run. The workflow compiles the Python sources and packages the Windows application folder as a ZIP.
\n\nA GitHub Actions workflow is included at Actions → Build Windows EXE. Run it manually or push a change to the desktop source files; download the `VidiPrintManager-Windows` artifact from a successful run. The workflow compiles the Python sources and packages the Windows application folder as a ZIP.\n
1. Download the repository using **Code → Download ZIP**.
2. Extract the ZIP completely to a normal folder, for example `C:\\Vidi-Printshop`.
3. Confirm Python 3.14 is installed by running `py -0p` in Command Prompt.
4. Open the extracted project folder and double-click `build_windows.bat`.
5. The script selects Python 3.14, installs compatible dependencies, checks core imports, and builds the app.
6. Find the executable at `dist\\VidiPrintManager\\VidiPrintManager.exe`.

Do not run the batch file from a ZIP preview. Extract the full project first. The build script changes to its own directory and checks for `requirements.txt`.

## WhatsApp workflow status
The first version watches a local Inbox folder. Save/download customer documents from WhatsApp Desktop into `Documents\\Vidi Print Manager\\Inbox` and they appear in the app. Direct QR account linking and automatic media retrieval are not implemented yet. A production connection should use the official WhatsApp Business Platform Cloud API, approved Embedded Signup/Coexistence where eligible, verified webhooks, and secure media retrieval. Do not automate WhatsApp Web sessions or scrape session cookies.

## Limitations
Printer settings such as paper size, duplex, colour mode and copies are driver-specific. The current foundation opens the OS print handler; verify settings in the driver dialog. Automatic crop can fail on low-contrast or cluttered photos; inspect corrected previews. The original file is never overwritten. This is an early development build and has not yet been validated on the shop's specific printer models.


## Online browser edition

An initial browser-based version is available alongside the Windows desktop application. See [ONLINE_README.md](ONLINE_README.md) for local run and cloud deployment instructions.

- Browser workspace with incoming file list and preview.
- Manual PDF/image uploads.
- Server-side image and ID-card auto-crop.
- Browser print dialog for the printer connected to the shop computer.

The online edition is a separate service. WhatsApp Cloud API intake and a secure local print bridge are not connected yet. Do not deploy without setting a strong `VIDI_ADMIN_PASSWORD`, HTTPS, and persistent storage.
