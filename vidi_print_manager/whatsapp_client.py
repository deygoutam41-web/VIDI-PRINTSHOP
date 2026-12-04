"""Polling client for the Vidi WhatsApp relay."""
from __future__ import annotations
import base64
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def fetch_next(relay_url: str, api_key: str, inbox: str | Path):
    """Fetch one WhatsApp attachment; returns (saved_path, customer_details) or (None, message)."""
    base = relay_url.strip().rstrip("/")
    if not base or not api_key.strip():
        return None, "WhatsApp relay is not configured."
    request = Request(
        base + "/desktop/next",
        headers={"X-Vidi-Relay-Key": api_key.strip(), "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return None, f"WhatsApp relay HTTP error: {exc.code}"
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return None, f"WhatsApp relay unavailable: {exc}"
    job = payload.get("job")
    if not job:
        return None, None
    try:
        raw = base64.b64decode(job["content_base64"], validate=True)
        folder = Path(inbox)
        folder.mkdir(parents=True, exist_ok=True)
        original = Path(job.get("filename") or "whatsapp_attachment").name
        customer = (job.get("customer_name") or "Unknown customer").strip()
        phone = (job.get("customer_phone") or "").strip()
        safe_customer = "".join(ch for ch in customer if ch.isalnum() or ch in " -_").strip()[:50] or "Customer"
        target = folder / f"WA_{safe_customer}_{job['id']}_{original}"
        target.write_bytes(raw)
        details = folder / (target.name + ".customer.txt")
        details.write_text(
            f"Customer: {customer}\nWhatsApp: {phone}\nMessage ID: {job.get('message_id','')}\n",
            encoding="utf-8",
        )
        return str(target), f"WhatsApp attachment received from {customer} ({phone or 'number unavailable'})."
    except Exception as exc:
        return None, f"Could not save WhatsApp attachment: {exc}"
