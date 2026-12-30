"""Locations and reuse history for the desktop tools."""
import os
from pathlib import Path
import sqlite3
import time
import json
import re
import uuid
import hashlib
from dataclasses import dataclass

BASE = Path(os.getenv("ORBITFORGE_HOME") or
            ("E:/OrbitForge" if os.name=="nt" and Path("E:/").is_dir() else Path.home()/"OrbitForge"))
CACHE = Path(os.getenv("ORBITFORGE_CACHE") or BASE/"Library"/"PolyHaven")
PROJECTS = BASE/"Projects"
VIDEOS = BASE/"Videos"
LEVELS = {"draft":"快速生成","normal":"高清画质","high":"极致画质"}


def generated():
    return BASE/"Library"/"Codex"


def setup():
    for p in (generated(),CACHE,PROJECTS,VIDEOS,BASE/"Queue",BASE/"Models",BASE/"Textures",BASE/"HDRI",BASE/"Cache"):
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
    db.execute("CREATE TABLE IF NOT EXISTS labels(asset TEXT PRIMARY KEY, label TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS stars(asset TEXT PRIMARY KEY)")
    return db


def remember(job,assets):
    with connect() as db:
        for url in assets.get("sources",{}).values():
            db.execute("INSERT OR REPLACE INTO uses VALUES(?,?,?,?)",
                       (str(job.resolve()),url.split("/")[-1],url,time.time()))


NAMES={"ceramic_vase_01":"陶瓷花瓶","dirt_floor":"泥土地面","fern_02":"蕨类植物",
       "fir_sapling":"冷杉幼树","forest_ground_04":"森林地面","forest_slope":"森林山坡",
       "grass_medium_01":"草丛 01","grass_medium_02":"草丛 02","misty_pines":"雾中松林",
       "mud_forest":"森林泥路","pine_bark":"松树皮","pine_sapling_small":"松树幼苗",
       "rock_moss_set_01":"苔藓岩石"}


@dataclass(frozen=True)
class Asset:
    folder: Path
    name: str
    source: str
    kind: str
    size: int
    used: int
    description: str
    image: Path | None

    def matches(self,query):
        words=" ".join((self.name,self.folder.name,self.kind,self.source,self.description)).casefold()
        return all(q in words for q in query.casefold().split())


def is_generated(key):
    return bool(re.fullmatch(r"codex_[0-9a-f]{32}|local_[0-9a-f]{64}",key))


def stars():
    with connect() as db:
        return {r[0] for r in db.execute("SELECT asset FROM stars")}


def favorite(key):
    with connect() as db:
        if not db.execute("DELETE FROM stars WHERE asset=?",(key,)).rowcount:
            db.execute("INSERT INTO stars VALUES(?)",(key,))


def fingerprint(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            digest.update(block)
    return digest.hexdigest()


def items(deleted=False):
    with connect() as db:
        counts={r[0]:r[1] for r in db.execute("SELECT asset,count(*) FROM uses GROUP BY asset")}
        labels=dict(db.execute("SELECT asset,label FROM labels"))
    result=[]
    for root,source in [(generated(),"Codex"),(CACHE,"Poly Haven")]:
        folders=(root/".trash").glob("*/*") if deleted else root.iterdir()
        for folder in folders:
            key=folder.name
            try:
                if (not re.fullmatch("[A-Za-z0-9_-]+",key) or not folder.is_dir()
                        or not folder.resolve().is_relative_to(root.resolve()) or folder.is_symlink()):
                    continue
                name=NAMES.get(key,key)
                description=key.replace("_"," ")
                if source=="Codex":
                    if not is_generated(key) or not (folder/"model.glb").is_file():
                        continue
                    meta=json.loads((folder/"asset.json").read_bytes())
                    name,description=meta["name"],meta["prompt"]
                files=[p for p in folder.rglob("*") if p.is_file() and not p.is_symlink()]
                suffixes={p.suffix.lower() for p in files}
                if suffixes & {".gltf",".glb"}:
                    kind="模型"
                elif ".hdr" in suffixes:
                    kind="环境光"
                elif suffixes & {".jpg",".jpeg",".png"}:
                    kind="贴图"
                else:
                    continue
                image=next((p for p in files if p.name.lower().startswith(("thumbnail","diffuse"))
                            or "_diff_" in p.name.lower()),None)
                origin="本地" if key.startswith("local_") else source
                result.append(Asset(folder,labels.get(key,name),origin,kind,sum(p.stat().st_size for p in files),
                                    counts.get(key,0),description,image))
            except (OSError,ValueError,KeyError,TypeError):
                continue
    return result


def inventory():
    for asset in items():
        yield asset.kind,asset.folder,asset.size,asset.used


def rename(asset,name):
    name=name.strip()
    if not 1<=len(name)<=48 or not name.isprintable():
        raise ValueError("请输入 1 到 48 个可见字符。")
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO labels VALUES(?,?)",(asset.folder.name,name))


def move_asset(asset,restore=False):
    root=(CACHE if asset.source=="Poly Haven" else generated()).resolve()
    original=asset.folder
    path=original.resolve(strict=True)
    trash=root/".trash"
    if (original.is_symlink() or not path.is_dir() or path.name!=original.name or
            not re.fullmatch("[A-Za-z0-9_-]+",path.name) or trash.resolve()!=trash):
        raise ValueError("素材位置异常，已取消。")
    if restore:
        if path.parent.parent!=trash or not re.fullmatch("[0-9a-f]{32}",path.parent.name):
            raise ValueError("回收站路径无效。")
        target=root/path.name
        if target.exists() or target.is_symlink():
            raise ValueError("素材已存在，未覆盖现有文件。")
        path.rename(target)
        path.parent.rmdir()
    else:
        if path.parent!=root:
            raise ValueError("只能移除素材库中的素材。")
        if asset.source=="Poly Haven" and not (root/(path.name+".json")).is_file():
            raise ValueError("未识别的本地目录，请在文件夹内管理。")
        if asset.source!="Poly Haven" and not is_generated(path.name):
            raise ValueError("未识别的模型。")
        target=trash/uuid.uuid4().hex/path.name
        target.parent.mkdir(parents=True)
        path.rename(target)
    return target
