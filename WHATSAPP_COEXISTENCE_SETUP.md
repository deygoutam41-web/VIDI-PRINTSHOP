# WhatsApp Business app connection for Vidi Print Manager

## Important: keep the existing number

Vidi uses Meta's official WhatsApp Cloud API with WhatsApp Business App Coexistence. Do not delete the WhatsApp Business account, uninstall the app, or migrate the number to API-only mode. During Meta Embedded Signup, select the flow that explicitly connects the existing WhatsApp Business app number. If Meta does not offer that option for the account, stop and resolve eligibility before proceeding.

Coexistence availability and eligibility are controlled by Meta. The business must complete Meta's supported Embedded Signup flow. Depending on Meta's current onboarding rules, app/partner configuration and business eligibility may be required. Keep the WhatsApp Business mobile app updated and available during setup.

## Architecture

- The Windows EXE stores customer files locally in `Documents/Vidi Print Manager/Inbox`.
- A small HTTPS relay receives Meta webhooks and retrieves supported incoming PDF/JPEG/PNG/WebP/TIFF attachments from Meta.
- The Windows app polls the relay every 15 seconds and imports received attachments into its local watched inbox.
- No WhatsApp Web automation, browser-cookie extraction, or unofficial session scraping is used.
- The relay currently accepts incoming image and document attachments. It does not import group messages, voice notes, video, or old chat history.

## Deploy the relay

Deploy `whatsapp_relay.py` to a Python host with a persistent disk and HTTPS. Install:

```bash
pip install -r requirements-online.txt
uvicorn whatsapp_relay:app --host 0.0.0.0 --port 8000
```

Configure these environment variables on the host (never commit their values):

- `META_APP_SECRET`: App Secret from Meta for webhook signature verification.
- `META_WEBHOOK_VERIFY_TOKEN`: a long random string used only during webhook verification.
- `META_WHATSAPP_ACCESS_TOKEN`: access token authorized to read media for the connected WhatsApp Business Account.
- `META_GRAPH_VERSION`: supported Graph API version, e.g. `v25.0`; use a version available to your Meta app.
- `VIDI_RELAY_API_KEY`: a separate long random secret used by the Windows PC.
- `VIDI_RELAY_DATA_DIR`: persistent storage directory for the queue and retrieved media.

Set the Meta webhook callback URL to `https://YOUR-HOST/webhook`, enter the same verify token, and subscribe the WhatsApp Business Account to the `messages` webhook field. Meta webhook requests are verified with the App Secret signature.

Check `https://YOUR-HOST/health` after deployment. Do not expose the relay over plain HTTP or use a weak/shared API key.

## Configure the Windows application

1. Build and open Vidi Print Manager.
2. Open **Application Settings**.
3. Under **WhatsApp Business connection**, enter the relay HTTPS URL (without a trailing slash) and the exact `VIDI_RELAY_API_KEY`.
4. Click **Save settings**.
5. Send a test PDF or supported photo to the connected WhatsApp Business number.
6. The attachment should appear in New Print Jobs after the next poll. Confirm the customer details in the adjacent `.customer.txt` sidecar file.

The relay URL and API key are stored in the local Vidi settings file under the current Windows user profile. Protect the Windows account and do not share that file.

## Current implementation limits

- Meta Embedded Signup is not automated by the desktop EXE. Complete the Coexistence onboarding in Meta's supported signup experience first.
- This repository supplies the webhook/media relay endpoint, but it does not provision a Meta app, business portfolio, phone-number registration, access token, public domain, or hosting account.
- Only image and document message types with the supported MIME types are queued.
- The desktop polls one item per 15-second interval. The relay marks an item delivered when it hands it to the desktop; keep the PC connected and the relay available.
- Test with non-sensitive sample documents first. Review every crop and print preview before printing.
- Meta may change eligibility, API versions, webhook payloads, and onboarding requirements. Check current Meta documentation before enabling the number.
