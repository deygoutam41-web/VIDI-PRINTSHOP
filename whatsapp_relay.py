"""Vidi Print Manager WhatsApp Cloud API relay.

Deploy this ASGI app on a public HTTPS host. It does not automate WhatsApp Web
or read browser cookies. The existing WhatsApp Business app number must be
onboarded through Meta Embedded Signup with the Coexistence option.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

APP_SECRET = os.getenv("META_APP_SECRET", "")
VERIFY_TOKEN = os.getenv("META_WEBHOOK_VERIFY_TOKEN", "")
ACCESS_TOKEN = os.getenv("META_WHATSAPP_ACCESS_TOKEN", "")
GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v25.0")
RELAY_API_KEY = os.getenv("VIDI_RELAY_API_KEY", "")
DATA_DIR = Path(os.getenv("VIDI_RELAY_DATA_DIR", "./whatsapp_relay_data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "whatsapp_queue.sqlite3"
MAX_MEDIA_BYTES = int(os.getenv("VIDI_MAX_MEDIA_BYTES", str(40 * 1024 * 1024)))
ALLOWED_MIME = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/tiff": ".tif",
}

app = FastAPI(title="Vidi Print Manager WhatsApp Relay", version="1.0.0")


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS incoming (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id TEXT UNIQUE NOT NULL,
            customer_name TEXT,
            customer_phone TEXT,
            original_filename TEXT,
            mime_type TEXT NOT NULL,
            media_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            local_filename TEXT,
            received_at INTEGER NOT NULL
        )
    """)
    return con


def verify_signature(raw: bytes, signature: str | None) -> bool:
    if not APP_SECRET or not signature or not signature.startswith("sha256="):
        return False
    digest = hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, signature)


def extract_media(payload: dict[str, Any]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {
                c.get("wa_id", ""): c.get("profile", {}).get("name", "")
                for c in value.get("contacts", [])
            }
            for msg in value.get("messages", []):
                kind = msg.get("type", "")
                media = msg.get(kind, {}) if kind in {"image", "document"} else {}
                media_id = media.get("id")
                mime = media.get("mime_type", "")
                ext = ALLOWED_MIME.get(mime)
                if not media_id or not ext:
                    continue
                name = media.get("filename") or f"whatsapp_{msg.get('id','file')}{ext}"
                name = Path(name).name
                name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:150] or f"attachment{ext}"
                found.append({
                    "message_id": msg.get("id", ""),
                    "customer_name": contacts.get(msg.get("from", ""), ""),
                    "customer_phone": msg.get("from", ""),
                    "filename": name,
                    "mime_type": mime,
                    "media_id": media_id,
                })
    return found


def download_media(media_id: str, destination: Path) -> tuple[str, int]:
    if not ACCESS_TOKEN:
        raise RuntimeError("META_WHATSAPP_ACCESS_TOKEN is not configured")
    base = f"https://graph.facebook.com/{GRAPH_VERSION}/{media_id}"
    headers = {"Authorization": f"Bearer {ACCESS_TOKEN}"}
    meta = requests.get(base, headers=headers, timeout=20)
    meta.raise_for_status()
    media_url = meta.json().get("url")
    if not media_url:
        raise RuntimeError("Meta did not return a media download URL")
    with requests.get(media_url, headers=headers, stream=True, timeout=45) as response:
        response.raise_for_status()
        total = 0
        with destination.open("wb") as output:
            for chunk in response.iter_content(1024 * 128):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_MEDIA_BYTES:
                    output.close()
                    destination.unlink(missing_ok=True)
                    raise RuntimeError("Attachment exceeds configured size limit")
                output.write(chunk)
    return destination.name, total


@app.get("/health")
def health():
    return {"ok": True, "service": "vidi-whatsapp-relay"}


@app.get("/webhook", response_class=PlainTextResponse)
def webhook_verify(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
):
    if hub_mode == "subscribe" and VERIFY_TOKEN and hmac.compare_digest(hub_verify_token or "", VERIFY_TOKEN):
        return hub_challenge or ""
    raise HTTPException(403, "Webhook verification failed")


@app.post("/webhook")
async def webhook(request: Request, x_hub_signature_256: str | None = Header(default=None)):
    raw = await request.body()
    if not verify_signature(raw, x_hub_signature_256):
        raise HTTPException(401, "Invalid Meta webhook signature")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON")
    items = extract_media(payload)
    inserted = 0
    with db() as con:
        for item in items:
            if not item["message_id"]:
                continue
            cur = con.execute(
                """INSERT OR IGNORE INTO incoming
                (message_id, customer_name, customer_phone, original_filename,
                 mime_type, media_id, received_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (item["message_id"], item["customer_name"], item["customer_phone"],
                 item["filename"], item["mime_type"], item["media_id"], int(time.time())),
            )
            inserted += cur.rowcount
    return {"received_media": len(items), "queued": inserted}


def require_relay_key(value: str | None):
    if not RELAY_API_KEY or not value or not hmac.compare_digest(value, RELAY_API_KEY):
        raise HTTPException(401, "Invalid relay API key")


@app.get("/desktop/next")
def desktop_next(x_vidi_relay_key: str | None = Header(default=None)):
    require_relay_key(x_vidi_relay_key)
    with db() as con:
        row = con.execute(
            "SELECT * FROM incoming WHERE status='pending' ORDER BY id LIMIT 1"
        ).fetchone()
        if row is None:
            return {"job": None}
        row = dict(row)
        safe_name = f"{row['id']}_{row['original_filename']}"
        destination = DATA_DIR / "downloaded" / safe_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            filename, size = download_media(row["media_id"], destination)
        except Exception as exc:
            con.execute("UPDATE incoming SET status='error' WHERE id=?", (row["id"],))
            raise HTTPException(502, f"Media retrieval failed: {exc}")
        con.execute(
            "UPDATE incoming SET status='delivered', local_filename=? WHERE id=?",
            (filename, row["id"]),
        )
        import base64
        return {"job": {
            "id": row["id"], "message_id": row["message_id"],
            "customer_name": row["customer_name"], "customer_phone": row["customer_phone"],
            "filename": row["original_filename"], "mime_type": row["mime_type"],
            "size": size, "content_base64": base64.b64encode(destination.read_bytes()).decode("ascii")
        }}


@app.get("/desktop/status")
def desktop_status(x_vidi_relay_key: str | None = Header(default=None)):
    require_relay_key(x_vidi_relay_key)
    with db() as con:
        pending = con.execute("SELECT COUNT(*) FROM incoming WHERE status='pending'").fetchone()[0]
        delivered = con.execute("SELECT COUNT(*) FROM incoming WHERE status='delivered'").fetchone()[0]
        errors = con.execute("SELECT COUNT(*) FROM incoming WHERE status='error'").fetchone()[0]
    return {"pending": pending, "delivered": delivered, "errors": errors}
