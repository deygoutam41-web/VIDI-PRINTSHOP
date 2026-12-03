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
    with connect() as con:
        cur = con.execute("INSERT INTO jobs(filename,path,status,created_at) VALUES(?,?,?,?)", (p.name, str(p), "Received", datetime.now().astimezone().isoformat(timespec="seconds")))
        return cur.lastrowid

def all_jobs():
    with connect() as con:
        return con.execute("SELECT id,filename,path,status,created_at FROM jobs ORDER BY id DESC LIMIT 300").fetchall()
