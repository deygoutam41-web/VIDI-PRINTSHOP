import sqlite3
from pathlib import Path
from datetime import datetime

DATA = Path.home() / "Documents" / "Vidi Print Manager"
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "jobs.sqlite3"

def connect():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, filename TEXT NOT NULL, path TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)")
    return con

def add(path):
    p = Path(path)
    resolved = str(p.resolve())
    with connect() as con:
        existing = con.execute("SELECT id FROM jobs WHERE path=? LIMIT 1", (resolved,)).fetchone()
        if existing:
            return existing[0]
        cur = con.execute(
            "INSERT INTO jobs(filename,path,status,created_at) VALUES(?,?,?,?)",
            (p.name, resolved, "Received", datetime.now().astimezone().isoformat(timespec="seconds")),
        )
        return cur.lastrowid

def all_jobs():
    with connect() as con:
        return con.execute("SELECT id,filename,path,status,created_at FROM jobs ORDER BY id DESC LIMIT 300").fetchall()
