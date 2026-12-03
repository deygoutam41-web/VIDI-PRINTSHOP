
# Vidi Print Manager — Online Edition (starter)

This adds a browser-based workspace alongside the existing Windows desktop application.

## Run locally (Python 3.14)
1. Install dependencies: `pip install -r requirements-online.txt`
2. Set an admin password before starting:
   - Windows CMD: `set VIDI_ADMIN_PASSWORD=choose-a-long-password`
   - Optional username: `set VIDI_ADMIN_USER=admin`
3. Start: `uvicorn web_app:app --host 0.0.0.0 --port 8000`
4. Open `http://127.0.0.1:8000` in a browser.

## Deploy online
Deploy this repository to a Python ASGI host (Render, Railway, Fly.io or a VPS), using:
- Build: `pip install -r requirements-online.txt`
- Start: `uvicorn web_app:app --host 0.0.0.0 --port $PORT`
- Set `VIDI_ADMIN_PASSWORD` to a long secret and set a persistent disk/path using `VIDI_DATA_DIR`.
- Use HTTPS. Do not expose the app publicly without a strong password and persistent storage.

## Important limitations of this starter
- This is an initial online workspace: manual uploads, inbox listing, image/PDF preview, server-side auto-crop and ID-card crop are implemented.
- Browser printing opens the print dialog on the computer running the browser. Select the shop printer there. A cloud server cannot directly enumerate or control USB/Wi-Fi printers attached to the shop PC.
- Direct WhatsApp Cloud API webhook/media download is not connected in this starter. Configure Meta Cloud API credentials and a public HTTPS webhook before enabling automatic WhatsApp intake.
- The current PDF crop endpoint processes page 1; multi-page page selection and PDF range printing are future work.
- Customer chats, job status, history database, multi-user roles, and audit logging are not implemented yet.
- The online app is separate from the existing PySide6 desktop build; the desktop executable is unchanged.
