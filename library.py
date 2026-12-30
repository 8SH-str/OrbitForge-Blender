"""Locations and reuse history for the desktop tools."""
import os
from pathlib import Path
import sqlite3
import time

BASE = Path(os.getenv("ORBITFORGE_HOME") or
            ("E:/OrbitForge" if os.name=="nt" and Path("E:/").is_dir() else Path.home()/"OrbitForge"))
CACHE = Path(os.getenv("ORBITFORGE_CACHE") or BASE/"Library"/"PolyHaven")
PROJECTS = BASE/"Projects"
VIDEOS = BASE/"Videos"
LEVELS = {"draft":"快速生成","normal":"高清画质","high":"极致画质"}


def setup():
    for p in (CACHE,PROJECTS,VIDEOS,BASE/"Queue",BASE/"Models",BASE/"Textures",BASE/"HDRI",BASE/"Cache"):
        p.mkdir(exist_ok=True,parents=True)


class Database(sqlite3.Connection):
    def __exit__(self,*args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


def connect():
    setup()
    db=sqlite3.connect(BASE/"Queue"/"library.sqlite",timeout=15,factory=Database)
    db.row_factory=sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS uses(project TEXT,asset TEXT,url TEXT,last REAL,PRIMARY KEY(project,asset))")
    return db


def remember(job,assets):
    with connect() as db:
        for url in assets.get("sources",{}).values():
            db.execute("INSERT OR REPLACE INTO uses VALUES(?,?,?,?)",
                       (str(job.resolve()),url.split("/")[-1],url,time.time()))


def inventory():
    with connect() as db:
        counts={r[0]:r[1] for r in db.execute("SELECT asset,count(*) FROM uses GROUP BY asset")}
    for folder in sorted(CACHE.iterdir()):
        if not folder.is_dir():
            continue
        files=[f for f in folder.rglob("*") if f.is_file()]
        if not files:
            continue
        suffixes={p.suffix.lower() for p in files}
        kind="模型" if ".gltf" in suffixes else "环境光" if ".hdr" in suffixes else "贴图"
        yield kind,folder,sum(p.stat().st_size for p in files),counts.get(folder.name,0)
