# Vidi Print Manager

Independent Windows desktop print workstation for print and Xerox shops.

## First milestone
- Local watched inbox for PDFs and images saved from WhatsApp Desktop.
- Manual file selection and drag/drop-ready workflow.
- Image preview with automatic page-edge detection, perspective correction and conservative deskew fallback.
- Windows installed-printer discovery.
- Operator-confirmed printing via the Windows print handler.
- SQLite local job history.

## WhatsApp QR integration
Direct QR-based account linking and incoming message media delivery are not part of this first milestone. The production integration should use the official WhatsApp Business Platform Cloud API with Meta-approved Embedded Signup/Coexistence where the account is eligible, a verified webhook, secure media retrieval and explicit consent. Do not automate WhatsApp Web or scrape session cookies.

## Requirements
Windows 10/11 64-bit; Python 3.12 recommended.

## Run
`pip install -r requirements.txt`
`python -m vidi_print_manager`

## Build
Run `build_windows.bat` to create a PyInstaller Windows build.

## Limitations
Printer settings such as paper size, duplex, colour mode and copies are driver-specific. The current foundation opens the OS print handler and asks the operator to verify settings. Automatic crop can fail on low-contrast or cluttered photos; inspect all corrected previews. The original file is never overwritten.