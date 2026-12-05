"""Temporary, LAN-only customer upload portal for Vidi Print Manager.

The portal binds to 0.0.0.0 so phones on the shop Wi-Fi can submit files.
A fresh random token is required for every app session. It does not expose
the inbox to the public internet or read WhatsApp messages automatically.
"""
from __future__ import annotations

import hmac
import json
import re
import secrets
import socket
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse

MAX_FILE_BYTES = 40 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
ID_CARD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def _safe_component(value: str, fallback: str = "Customer", limit: int = 48) -> str:
    value = re.sub(r"[^A-Za-z0-9._ -]", "_", (value or "").strip())
    value = re.sub(r"\s+", "_", value).strip("._-")
    return (value[:limit] or fallback)


def _lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No application payload is sent; this asks Windows which interface
        # would be used to reach an external address.
        sock.connect(("8.8.8.8", 80))
        address = sock.getsockname()[0]
        if address and not address.startswith("127."):
            return address
    except OSError:
        pass
    finally:
        sock.close()
    try:
        address = socket.gethostbyname(socket.gethostname())
        if not address.startswith("127."):
            return address
    except OSError:
        pass
    raise RuntimeError("No active Wi-Fi/LAN IPv4 address found. Connect the shop PC to the same Wi-Fi as the customer phone.")


def _page(shop_name: str) -> str:
    safe_shop = (shop_name or "Vidi Print Shop").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#13213b">
<title>Send documents to SHOP_NAME</title>
<style>
:root{font-family:Arial, sans-serif;color:#18243a;background:#f2f5fa}
*{box-sizing:border-box}body{margin:0;padding:18px 12px 36px}
main{max-width:560px;margin:auto;background:#fff;border:1px solid #e1e7f0;border-radius:18px;padding:20px;box-shadow:0 10px 30px #14213b12}
h1{font-size:23px;margin:0 0 6px}.sub{color:#61718a;font-size:14px;line-height:1.5;margin:0 0 20px}
label{display:block;font-weight:650;font-size:14px;margin:15px 0 7px}
input,select,textarea{width:100%;font:inherit;padding:12px;border:1px solid #cbd5e1;border-radius:9px;background:white}
input[type=file]{padding:10px;background:#f8fafc}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.note{font-size:12px;color:#62718a;line-height:1.5;margin-top:7px}
.idbox{display:none;padding:12px;border:1px dashed #9eacc0;border-radius:10px;margin-top:12px;background:#f8fafc}
button{border:0;border-radius:10px;padding:14px 16px;background:#169b62;color:white;font-size:16px;font-weight:700;width:100%;margin-top:20px}
button:disabled{opacity:.55}.privacy{background:#eef5ff;color:#335078;border-radius:9px;padding:12px;font-size:12px;line-height:1.5;margin-top:16px}
#status{display:none;margin-top:15px;padding:12px;border-radius:9px;background:#e8f7ef;color:#17633d;line-height:1.5}
#progress{width:100%;height:8px;margin-top:12px;display:none}
@media(max-width:420px){main{padding:16px}.row{grid-template-columns:1fr}}
</style></head>
<body><main>
<h1>SHOP_NAME</h1>
<p class="sub">Send your document to the print shop. Check your files before submitting.</p>
<form id="sendForm">
<label for="customer">Customer name *</label><input id="customer" name="customer" required maxlength="80" autocomplete="name" placeholder="Your name">
<div class="row"><div><label for="phone">Mobile number</label><input id="phone" name="phone" inputmode="tel" maxlength="20" placeholder="Mobile number"></div>
<div><label for="service">Print service *</label><select id="service" name="service"><option>Document Xerox</option><option>ID Card (front + back)</option><option>Passport Photo</option></select></div></div>
<div id="normalBox"><label for="files">Choose document(s) *</label><input type="file" id="files" name="files" multiple accept=".pdf,image/*"><p class="note">PDF, JPG, PNG and supported image files. Maximum 40 MB per file.</p></div>
<div class="idbox" id="idBox"><label for="front">ID card — Front side *</label><input type="file" id="front" accept="image/*" capture="environment">
<label for="back">ID card — Back side *</label><input type="file" id="back" accept="image/*" capture="environment">
<p class="note">Take a clear photo of the complete card on a plain surface. Avoid glare and shadows. The app will try to detect all four corners; the shop operator must inspect the crop before printing.</p></div>
<div class="row"><div><label for="colour">Print mode</label><select id="colour" name="colour"><option>Black &amp; White</option><option>Colour</option></select></div>
<div><label for="copies">Copies</label><input id="copies" name="copies" type="number" min="1" max="99" value="1"></div></div>
<label for="notes">Instructions (optional)</label><textarea id="notes" name="notes" rows="3" maxlength="500" placeholder="Page range, paper size or other instruction"></textarea>
<div class="privacy">Privacy: files go directly to the shop computer over the same local Wi-Fi network. Do not submit documents unless you agree to share them with the shop for printing.</div>
<button id="submit" type="submit">Send to Print Shop</button><progress id="progress" max="100" value="0"></progress>
<div id="status" role="status"></div>
</form></main>
<script>
const form=document.getElementById('sendForm'),service=document.getElementById('service');
const idBox=document.getElementById('idBox'),normalBox=document.getElementById('normalBox');
const progress=document.getElementById('progress'),statusBox=document.getElementById('status'),submit=document.getElementById('submit');
function updateService(){const isId=service.value.startsWith('ID Card');idBox.style.display=isId?'block':'none';normalBox.style.display=isId?'none':'block';}
service.addEventListener('change',updateService);updateService();
form.addEventListener('submit',event=>{
 event.preventDefault();statusBox.style.display='none';
 const isId=service.value.startsWith('ID Card'),fd=new FormData();
 fd.append('token',new URLSearchParams(location.search).get('token')||'');
 fd.append('customer_name',document.getElementById('customer').value.trim());
 fd.append('phone',document.getElementById('phone').value.trim());
 fd.append('service',service.value);fd.append('colour',document.getElementById('colour').value);
 fd.append('copies',document.getElementById('copies').value);fd.append('notes',document.getElementById('notes').value);
 if(isId){
  const front=document.getElementById('front').files[0],back=document.getElementById('back').files[0];
  if(!front||!back){alert('Please select both front and back photos.');return;}
  fd.append('front',front);fd.append('back',back);
 }else{
  const files=document.getElementById('files').files;
  if(!files.length){alert('Please select at least one document.');return;}
  for(const file of files)fd.append('files',file);
 }
 const xhr=new XMLHttpRequest();xhr.open('POST','/upload');xhr.responseType='json';
 xhr.upload.onprogress=e=>{if(e.lengthComputable){progress.style.display='block';progress.value=Math.round(e.loaded/e.total*100)}};
 xhr.onload=()=>{submit.disabled=false;progress.style.display='none';if(xhr.status>=200&&xhr.status<300){const d=xhr.response||{};statusBox.style.display='block';statusBox.textContent='Received successfully. Your job number is '+d.job_id+'. '+(d.message||'Please confirm print details at the counter.');form.reset();updateService();}else{statusBox.style.display='block';statusBox.style.background='#fff0ed';statusBox.style.color='#9b2c20';statusBox.textContent=(xhr.response&&xhr.response.detail)||'Upload failed. Please try again.'}};
 xhr.onerror=()=>{submit.disabled=false;progress.style.display='none';alert('Could not connect to the shop PC. Check that both devices are on the same Wi-Fi.');};
 submit.disabled=true;xhr.send(fd);
});
</script></body></html>""".replace("SHOP_NAME", safe_shop)


def create_app(inbox_dir: str | Path, token: str, shop_name: str):
    inbox = Path(inbox_dir)
    inbox.mkdir(parents=True, exist_ok=True)
    raw_dir = inbox.parent / "CustomerUploads"
    processed_dir = inbox.parent / "Processed"
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Vidi Customer Upload")

    def check_token(value: str):
        if not value or not hmac.compare_digest(value, token):
            raise HTTPException(status_code=403, detail="Upload link expired or invalid. Ask the shop for a new QR code.")

    async def save_upload(upload: UploadFile, destination: Path):
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=415, detail=f"Unsupported file type: {suffix or 'unknown'}")
        total = 0
        with destination.open("wb") as output:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_FILE_BYTES:
                    output.close()
                    destination.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="Each file must be 40 MB or smaller.")
                output.write(chunk)
        if total == 0:
            destination.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="An empty file cannot be uploaded.")
        return total

    def save_metadata(target: Path, data: dict):
        sidecar = target.with_name(target.name + ".customer.json")
        sidecar.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @app.get("/", response_class=HTMLResponse)
    def customer_page(token_query: str = Query(default="", alias="token")):
        # Accept ?token=... from QR code. Parameter name differs from POST field.
        check_token(token_query)
        return HTMLResponse(_page(shop_name))

    @app.post("/upload")
    async def upload(
        token_form: str = Form(..., alias="token"),
        customer_name: str = Form(...),
        phone: str = Form(""),
        service: str = Form("Document Xerox"),
        colour: str = Form("Black & White"),
        copies: int = Form(1),
        notes: str = Form(""),
        files: Optional[list[UploadFile]] = File(default=None),
        front: Optional[UploadFile] = File(default=None),
        back: Optional[UploadFile] = File(default=None),
    ):
        check_token(token_form)
        customer_name = customer_name.strip()[:80]
        if not customer_name:
            raise HTTPException(status_code=400, detail="Enter your name.")
        if not 1 <= copies <= 99:
            raise HTTPException(status_code=400, detail="Copies must be between 1 and 99.")
        valid_services = {"Document Xerox", "ID Card (front + back)", "Passport Photo"}
        if service not in valid_services:
            raise HTTPException(status_code=400, detail="Invalid print service.")
        job_id = uuid.uuid4().hex[:8].upper()
        customer_slug = _safe_component(customer_name)
        meta = {
            "job_id": job_id, "customer_name": customer_name, "phone": phone.strip()[:20],
            "service": service, "colour": colour if colour in {"Colour", "Black & White"} else "Black & White",
            "copies": copies, "notes": notes.strip()[:500], "received_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "Android LAN Upload"
        }

        if service == "ID Card (front + back)":
            if not front or not back:
                raise HTTPException(status_code=400, detail="Both front and back photos are required.")
            if Path(front.filename or "").suffix.lower() not in ID_CARD_EXTENSIONS or Path(back.filename or "").suffix.lower() not in ID_CARD_EXTENSIONS:
                raise HTTPException(status_code=415, detail="ID card front and back must be image files.")
            saved_raw = []
            for label, upload_file in (("FRONT", front), ("BACK", back)):
                target = raw_dir / f"ID_{job_id}_{label}_{customer_slug}{Path(upload_file.filename or '').suffix.lower()}"
                await save_upload(upload_file, target)
                saved_raw.append(target)
            corrected = []
            crop_errors = []
            try:
                from .image_tools import auto_correct
                for label, source in zip(("FRONT", "BACK"), saved_raw):
                    output = processed_dir / f"ID_{job_id}_{label}_cropped.jpg"
                    ok, message = auto_correct(str(source), str(output), mode="card")
                    if ok and output.exists():
                        corrected.append(output)
                    else:
                        crop_errors.append(f"{label}: {message}")
            except Exception as exc:
                crop_errors.append(str(exc))

            if len(corrected) == 2:
                try:
                    import fitz
                    page_width, page_height = 595.276, 841.890
                    card_width, card_height = 85.60 * 72 / 25.4, 53.98 * 72 / 25.4
                    x = (page_width - card_width) / 2
                    y_positions = [205.0, 485.0]
                    document = fitz.open()
                    page = document.new_page(width=page_width, height=page_height)
                    for label, image_path, y in zip(("FRONT", "BACK"), corrected, y_positions):
                        rect = fitz.Rect(x, y, x + card_width, y + card_height)
                        page.insert_image(rect, filename=str(image_path), keep_proportion=False)
                        page.draw_rect(rect, color=(0.35, 0.42, 0.52), width=0.5)
                        page.insert_text((x, y - 6), label, fontsize=7, color=(0.35, 0.42, 0.52))
                    pdf_path = inbox / f"ID_{job_id}_{customer_slug}_FRONT_BACK_A4.pdf"
                    document.save(pdf_path)
                    document.close()
                    save_metadata(pdf_path, {**meta, "files": [str(p) for p in saved_raw], "auto_crop": "success"})
                    return {"job_id": job_id, "saved": [pdf_path.name], "message": "Both sides were automatically cropped to the card edges and placed on one A4 sheet at 85.60 × 53.98 mm each. Inspect the preview before printing."}
                except Exception as exc:
                    crop_errors.append(f"A4 layout failed: {exc}")

            # Preserve both original images and mark them as a linked job for staff review.
            saved = []
            for label, source in zip(("FRONT", "BACK"), saved_raw):
                target = inbox / f"ID_{job_id}_{label}_{customer_slug}{source.suffix.lower()}"
                target.write_bytes(source.read_bytes())
                save_metadata(target, {**meta, "side": label, "auto_crop": "needs staff review", "crop_note": " ".join(crop_errors)})
                saved.append(target.name)
            return {"job_id": job_id, "saved": saved, "message": "Both photos were received, but automatic corner detection needs staff review. The original photos are preserved."}

        incoming = files or []
        if not incoming:
            raise HTTPException(status_code=400, detail="Select at least one document.")
        saved = []
        for index, upload_file in enumerate(incoming, 1):
            suffix = Path(upload_file.filename or "").suffix.lower()
            original_name = _safe_component(Path(upload_file.filename or "document").stem, "document", 60)
            target = inbox / f"WEB_{job_id}_{customer_slug}_{index}_{original_name}{suffix}"
            await save_upload(upload_file, target)
            save_metadata(target, meta)
            saved.append(target.name)
        return {"job_id": job_id, "saved": saved, "message": f"{len(saved)} document(s) were sent to the shop."}

    return app


def start_customer_portal(inbox_dir: str | Path, shop_name: str = "Vidi Print Shop"):
    token = secrets.token_urlsafe(24)
    app = create_app(inbox_dir, token, shop_name)
    config = uvicorn.Config(app, host="0.0.0.0", port=0, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="VidiCustomerUpload", daemon=True)
    thread.start()
    deadline = time.time() + 12
    while time.time() < deadline and not server.started and thread.is_alive():
        time.sleep(0.1)
    if not server.started or not server.servers:
        server.should_exit = True
        thread.join(timeout=2)
        raise RuntimeError("Could not start the customer upload server. Check whether the port is blocked or another app is using the network.")
    try:
        port = server.servers[0].sockets[0].getsockname()[1]
        ip = _lan_ip()
    except Exception:
        server.should_exit = True
        thread.join(timeout=2)
        raise
    url = f"http://{ip}:{port}/?token={token}"
    return server, thread, url, token
