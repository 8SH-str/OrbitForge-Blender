"""Retrieve CC0 glTF bundles, textures and lighting from Poly Haven."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import uuid

AGENT = "OrbitForge/3.0 (https://github.com/8SH-str/OrbitForge-Blender; Blender scene renderer)"
ROLES = {
    "conifer": ("models","fir_sapling","pine_sapling_small"),
    "fern": ("models","fern_02","nettle_plant"),
    "rocks": ("models","rock_moss_set_01","rock_moss_set_02"),
    "grass": ("models","grass_medium_01","grass_medium_02"),
    "track": ("textures","dirt_floor","mud_forest","forest_ground_04"),
    "floor": ("textures","forest_ground_04","forest_leaves_03","forest_ground_05"),
    "bark": ("textures","pine_bark","bark_brown_02"),
    "sky": ("hdris","forest_slope","forest_grove","misty_pines","sunset_forest")
}


def read(url):
    if urlsplit(url).hostname not in {"api.polyhaven.com","dl.polyhaven.org","dl.polyhaven.com"} or not url.startswith("https://"):
        raise ValueError("Unexpected source: "+url)
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=60) as f:
                return f.read()
        except OSError:
            if attempt==2:
                raise
            time.sleep(1+attempt)


def metadata(root,key,endpoint):
    p = root/(key+".json")
    if not p.is_file():
        data = read("https://api.polyhaven.com/"+endpoint)
        json.loads(data)
        p.write_bytes(data)
    return json.loads(p.read_bytes())


def catalog(root):
    root.mkdir(parents=True,exist_ok=True)
    def find(role):
        group,*ids = ROLES[role]
        table = metadata(root,group,"assets?t="+group)
        return [(i,table[i].get("name",i)) for i in ids if i in table]
    return {role:find(role) for role in ROLES}


def fetch(pair):
    path,spec = pair
    path.parent.mkdir(exist_ok=True,parents=True)
    def valid(data):
        return len(data)==spec["size"] and hashlib.md5(data,usedforsecurity=False).hexdigest()==spec["md5"]
    if path.is_file() and valid(path.read_bytes()):
        return
    if spec["size"]>120_000_000:
        raise ValueError("Asset exceeds the per-file budget")
    data = read(spec["url"])
    if not valid(data):
        raise ValueError("Incomplete download: "+str(path))
    tmp = path.with_suffix("."+uuid.uuid4().hex)
    tmp.write_bytes(data)
    tmp.replace(path)
    print("Poly Haven:",path.name,flush=True)


def prepare(root, choices=None,subject=None):
    root = Path(root).resolve()
    choices = choices or {}
    if subject is not None:
        models = metadata(root,"models","assets?t=models")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",subject) or subject not in models:
            raise ValueError("Unknown model ID")
        available = {"subject":[(subject,subject)]}
    else:
        available = catalog(root)
    result = {}
    sources = {}
    todo = []
    for role,items in available.items():
        ids = [i for i,title in items]
        if not ids:
            raise ValueError("Poly Haven missing "+role)
        name = choices.get(role)
        if name not in ids:
            name = ids[0]
        meta = metadata(root,name,"files/"+name)
        dest = root/name
        sources[role] = "https://polyhaven.com/a/"+name
        if role=="subject" or ROLES[role][0]=="models":
            if not meta.get("gltf",{}).get("1k",{}).get("gltf"):
                raise ValueError("该模型没有可用的 glTF 文件，请换一个物品。")
            doc = meta["gltf"]["1k"]["gltf"]
            path = dest/(name+".gltf")
            result[role] = str(path)
            todo.append((path,doc))
            for key,spec in doc["include"].items():
                if not re.fullmatch(r"(textures/)?[a-zA-Z0-9_.-]+\.(jpg|png|bin|jpeg)",key):
                    raise ValueError(key)
                todo.append((dest/key,spec))
        elif role=="sky":
            path = dest/"sky.hdr"
            todo.append((path,meta["hdri"]["1k"]["hdr"]))
            result[role] = str(path)
        else:
            result[role] = {}
            for component in ["Diffuse","nor_gl","Rough"]:
                res = "2k" if role=="track" else "1k"
                path = dest/(component+"-"+res+".jpg")
                todo.append((path,meta[component][res]["jpg"]))
                result[role][component] = str(path)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch,todo))
    for role in (["subject"] if subject else ["conifer","fern","rocks","grass"]):
        doc = json.loads(Path(result[role]).read_bytes())
        for item in doc.get("images",[])+doc.get("buffers",[]):
            if "uri" in item and not re.fullmatch(r"(textures/)?[a-zA-Z0-9_.-]+\.(jpg|png|bin|jpeg)",item["uri"]):
                raise ValueError("External model dependency")
    return {"paths":result,"sources":sources,"license":"CC0 1.0","provider":"Poly Haven"}


if __name__=="__main__":
    import sys
    target = Path(sys.argv[1])
    assets = prepare(target)
    (target/"manifest.json").write_text(json.dumps(assets,indent=2),encoding="utf8")
