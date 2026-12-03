from pathlib import Path
from datetime import datetime, timezone
import os, secrets, base64
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Header
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("VIDI_DATA_DIR", ROOT / "online_data"))
INBOX = DATA / "Inbox"
PROCESSED = DATA / "Processed"
INBOX.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)
ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

app = FastAPI(title="Vidi Print Manager Online")
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")

def require_auth(authorization: str | None = Header(default=None)):
    username = os.getenv("VIDI_ADMIN_USER", "admin")
    password = os.getenv("VIDI_ADMIN_PASSWORD")
    if not password:
        raise HTTPException(503, "Set VIDI_ADMIN_PASSWORD before using the online service.")
    expected = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(401, "Login required", headers={"WWW-Authenticate": "Basic"})
    return username

@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")

@app.get("/api/jobs")
def jobs(_user=Depends(require_auth)):
    items = []
    for p in sorted(INBOX.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file() and p.suffix.lower() in ALLOWED:
            stat = p.stat()
            items.append({"id": p.name, "name": p.name, "size": stat.st_size,
                          "received": datetime.fromtimestamp(stat.st_mtime, timezone.utc).astimezone().isoformat(timespec="minutes"),
                          "kind": p.suffix.lower()[1:]})
    return {"jobs": items[:300]}

@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...), _user=Depends(require_auth)):
    saved = []
    for file in files:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in ALLOWED:
            continue
        safe_name = Path(file.filename or "upload").name
        target = INBOX / f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{safe_name}"
        data = await file.read()
        if len(data) > 40 * 1024 * 1024:
            continue
        target.write_bytes(data)
        saved.append(target.name)
    return {"saved": saved}

@app.get("/api/file/{name}")
def get_file(name: str, _user=Depends(require_auth)):
    path = INBOX / Path(name).name
    if not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=path.name)

class CropRequest(BaseModel):
    filename: str
    mode: str = "document"
    page: int = 1

@app.post("/api/crop")
def crop(req: CropRequest, _user=Depends(require_auth)):
    source = INBOX / Path(req.filename).name
    if not source.is_file():
        raise HTTPException(404, "File not found")
    image_source = source
    if source.suffix.lower() == ".pdf":
        try:
            import fitz
            with fitz.open(source) as pdf:
                if req.page < 1 or req.page > len(pdf):
                    raise HTTPException(400, "PDF page out of range")
                pix = pdf[req.page - 1].get_pixmap(matrix=fitz.Matrix(3, 3), alpha=False)
                image_source = PROCESSED / f"{source.stem}_page{req.page}.png"
                pix.save(image_source)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(400, f"Could not render PDF page: {exc}")
    try:
        from vidi_print_manager.image_tools import auto_correct
        output = PROCESSED / f"{image_source.stem}_{req.mode}_crop.jpg"
        ok, message = auto_correct(str(image_source), str(output), mode=req.mode)
        if not ok:
            raise HTTPException(422, message)
        return {"filename": output.name, "message": message}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"Crop failed: {exc}")

@app.get("/api/processed/{name}")
def processed(name: str, _user=Depends(require_auth)):
    path = PROCESSED / Path(name).name
    if not path.is_file():
        raise HTTPException(404, "Processed image not found")
    return FileResponse(path, filename=path.name)
