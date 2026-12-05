# Vidi Print Manager

Windows-first print and Xerox shop workstation with a customer upload portal on the shop's local Wi-Fi.

## Current features
- Windows desktop app with a watched Vidi inbox, a configurable recursive WhatsApp Desktop downloads-folder watcher, PDF/image preview and page navigation.
- Manual file import and optional official WhatsApp Business Cloud API relay (after Meta Coexistence onboarding).
- Automatic image/document edge correction and ID-card perspective crop, with the original preserved.
- Automatic image enhancement controls.
- Installed Windows printer discovery and operator-confirmed printing through the Windows print handler.
- SQLite local history.
- Android customer upload portal: open **Android Upload** in the desktop app, show the QR code, and let customers upload Xerox documents or separate ID-card front/back photos from a phone on the same Wi-Fi.
- ID-card front/back auto-crop attempt and A4 PDF creation at approximately 86 × 54 mm per side. When corner detection is uncertain, the original front and back images are preserved separately for staff review.

## Build on Windows
- Windows 10/11, 64-bit.
- Python 3.14 (64-bit) and installed printer drivers.

1. Download this repository using **Code → Download ZIP** and extract it to a normal folder.
2. Run `build_windows.bat`.
3. After a successful build, open `dist\VidiPrintManager\VidiPrintManager.exe`.

The GitHub Actions workflow also builds a Windows ZIP artifact for pushes to `main` and `feature/**`, and can be run manually from Actions.

## Android customer upload
1. Start Vidi Print Manager on the shop PC.
2. Connect the PC and customer's Android phone to the same private Wi-Fi network.
3. Click **Android Upload**.
4. Show the QR code to the customer. The customer scans it, enters their name, chooses Xerox or ID Card, and submits the file(s).
5. Uploaded files appear in the desktop app's incoming queue.

The upload server runs on the shop PC and binds to its LAN interface. A random session token is embedded in the QR URL; it changes each time the portal is started. The server stops when the desktop app closes. Windows Firewall may ask whether to allow the app on a private network. Do not allow it on public networks. If the phone cannot open the page, verify both devices are on the same Wi-Fi and that the router does not isolate wireless clients.

For sensitive documents, use only a trusted private network. The portal is intended for use inside the shop; it is not an internet-hosted customer service.

## WhatsApp
The desktop app watches `Documents\Vidi Print Manager\Inbox` for supported files saved from WhatsApp Desktop. The optional WhatsApp Business relay requires a Meta app, eligible Coexistence onboarding, HTTPS hosting and server-side credentials. It is not enabled automatically. Do not automate WhatsApp Web or scrape session cookies.

## Important limitations
- The WhatsApp Desktop folder watcher imports files only after WhatsApp Desktop has actually saved them to the selected local folder. It does not read unsaved chat media or silently access WhatsApp messages. Direct Android Share-sheet registration as a native app is a later native Android packaging task.
- ID card corner detection is automatic where the image has a clear, contrasting boundary. Review every crop. Failed detection preserves the original front/back images for staff handling; fully interactive manual corner handles are not included yet.
- The A4 ID sheet uses a default physical card size of approximately 86 × 54 mm. Confirm the printer's actual-size scaling and margins before production.
- Printer selection and final settings are confirmed in the Windows print handler/driver dialog. The application does not silently override every vendor-specific paper, duplex or colour setting.
- Test with non-sensitive sample documents before live customer use.
