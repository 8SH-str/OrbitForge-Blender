"""Local asset ingestion and content-addressed project resources."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import unquote,urlsplit

import library
import changes

ROOT=Path(__file__).resolve().parent
FORMATS=(".glb",".gltf",".fbx",".obj",".stl",".blend")


def run(exe,*args,blend=None):
    cmd=[exe,"-b","--disable-autoexec",str(blend) if blend else "--factory-startup",
         "--python-exit-code","1","-P",str(ROOT/"prepare_mesh.py"),"--",*map(str,args)]
    proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if proc.returncode:
        raise ValueError("读取失败，请检查模型格式、贴图和 Blender 版本。")


def signature(path):
    # Include referenced sidecars, even when two files have identical geometry.
    ext=path.suffix.lower()
    if ext not in FORMATS or not path.is_file():
        raise ValueError("请选择 GLB、glTF、FBX、OBJ、STL 或 BLEND 文件。")
    digest=hashlib.sha256()
    digest.update(bytes.fromhex(library.fingerprint(path)))
    others=set()
    if ext==".gltf":
        data=json.loads(path.read_bytes())
        for entry in data.get("buffers",[])+data.get("images",[]):
            uri=entry.get("uri","")
            if not uri or uri.startswith("data:"):
                continue
            target=(path.parent/unquote(uri)).resolve()
            if urlsplit(uri).scheme or not target.is_relative_to(path.parent.resolve()):
                raise ValueError("glTF 外部引用应位于模型目录内。")
            others.add(target)
    if ext in (".obj",".fbx",".blend"):
        for folder in [path.parent,path.parent/"textures"]:
            if folder.is_dir():
                others.update(p for p in folder.iterdir() if p.suffix.lower() in
                              (".mtl",".jpg",".jpeg",".png",".tif",".tga",".webp") and p.is_file())
    for file in sorted(others):
        digest.update(file.name.encode())
        digest.update(bytes.fromhex(library.fingerprint(file)))
    return digest.hexdigest()


def publish(path,dest):
    try:
        path.rename(dest)
    except OSError:
        if not dest.is_dir():
            raise


def import_local(exe,path):
    path=Path(path).resolve(strict=True)
    library.setup()
    key="local_"+signature(path)
    target=library.generated()/key
    if target.is_dir():
        return key,False
    if next((library.generated()/".trash").glob("*/"+key),None):
        raise ValueError("这个模型在回收站中，请先恢复。")
    with tempfile.TemporaryDirectory(dir=library.generated(),prefix=".import-") as tmp:
        d=Path(tmp)/"prop"
        d.mkdir()
        run(exe,path,d,"thumb")
        if not (d/"model.glb").is_file() or not (d/"mesh"/"view.json").exists():
            raise ValueError("模型转换未完成")
        (d/"asset.json").write_text(json.dumps(dict(name=path.stem,prompt=path.name),ensure_ascii=False),encoding="utf8")
        publish(d,target)
    return key,True


def source_model(asset):
    return asset.folder/("model.glb" if asset.source!="Poly Haven" else asset.folder.name+".gltf")


def model_cache(exe,asset):
    if (asset.folder/"mesh"/"view.json").exists():
        return asset.folder
    src=source_model(asset)
    dst=library.BASE/"Cache"/"Objects"/signature(src)
    if not dst.is_dir():
        dst.parent.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
            d=Path(tmp)/"prop"
            d.mkdir()
            run(exe,src,d,"thumb")
            publish(d,dst)
    return dst


def attach(exe,project,asset):
    store=project/"resources"
    store.mkdir(exist_ok=True)
    if asset.kind=="模型":
        src=model_cache(exe,asset)
        key=library.fingerprint(src/"model.glb")
        files={"model.glb":src/"model.glb","mesh":src/"mesh"}
    elif asset.kind=="环境光":
        path=asset.folder/"sky.hdr"
        key=library.fingerprint(path)
        files={"sky.hdr":path}
    else:
        files={p.name:p for p in asset.folder.glob("*.jpg")}
        if not any(x.startswith("Diffuse") for x in files):
            raise ValueError("此素材缺少基础颜色贴图。")
        key=hashlib.sha256("".join(library.fingerprint(files[n]) for n in sorted(files)).encode()).hexdigest()
    dest=changes.resource(project,key)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=store) as tmp:
            root=Path(tmp)/"bundle"
            root.mkdir()
            for name,src in files.items():
                if src.is_dir():
                    shutil.copytree(src,root/name)
                else:
                    shutil.copyfile(src,root/name)
            publish(root,dest)
    library.remember(project,{"sources":{"key":"library:///"+asset.folder.name}})
    return key


def index(exe,project):
    path=project/"viewport"
    if "slots" in json.loads((path/"view.json").read_bytes()):
        return path
    upgraded=project/"viewport36"
    if not upgraded.exists():
        with tempfile.TemporaryDirectory(dir=project) as tmp:
            dest=Path(tmp)/"data"
            run(exe,"index",dest,blend=project/"scene.blend")
            publish(dest,upgraded)
    return upgraded
