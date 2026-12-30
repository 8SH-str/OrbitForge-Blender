"""Orchestrate local jobs. The model can only return validated shot settings."""
from pathlib import Path
import json
import os
import subprocess
import sys
import re
import random
import uuid
import shutil

import copilot
from director import interpret
from haven import prepare
from orbitforge import MOTIONS

ROOT = Path(__file__).resolve().parent
from library import CACHE, remember, generated, is_generated
SCENES = {"ride":"森林骑行","studio":"产品转台","car":"汽车展台","gallery":"水岸拱廊","forest":"风格化林间公路"}


def write(file,value):
    tmp = file.with_suffix(".pending")
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding="utf8")
    tmp.replace(file)


def local(text):
    if re.search("下坡|速降|骑行|山地车|自行车|森林|downhill|ride|cycling|bike",text,re.I):
        shot = {"scene":"ride","motion":"pov"}
    else:
        shot = interpret(text)
    shot["weather"] = next((k for k,match in [("snow","雪|snow"),("rain","下雨|雨中|rain"),
        ("mist","雾|雨后|mist|fog"),("sunset","夕阳|傍晚|日落|sunset")] if re.search(match,text,re.I)),"sun")
    shot["pace"] = "fast" if re.search("快|高速|速降|fast",text,re.I) else "gentle" if re.search("慢|slow",text,re.I) else "flow"
    return shot


def config(shot,seconds,vertical,quality):
    if type(seconds) is not int or not 1<=seconds<=10800 or shot["scene"] not in SCENES:
        raise ValueError("请选择 1 秒到 3 小时的时长")
    w,h,samples = {"draft":(768,432,6),"normal":(1280,720,16),"high":(1920,1080,32)}[quality]
    if vertical:
        w,h = h,w
    scene = shot["scene"]
    moves = MOTIONS.get(scene,("pov",))
    cfg = dict(shot)
    cfg.update(width=w,height=h,seconds=seconds,fps=24,samples=samples,
               seed=random.randrange(100000),
               motion=shot.get("motion") if shot.get("motion") in moves else moves[0],
               exposure={"bright":.45,"dark":-.45}.get(shot.get("light"),0),
               pitch={"down":-5,"up":5}.get(shot.get("tilt"),0))
    return cfg


def repair(cfg,review):
    if review["quality"]=="blocked":
        cfg["seed"] = (cfg["seed"]+7919)%100000
        return True
    if review["quality"]=="pass":
        return False
    cfg["pitch"] += {"higher":4,"lower":-4}.get(review["aim"],0)
    cfg["exposure"] += {"brighter":.6,"darker":-.6}.get(review["exposure"],0)
    return True


def run(job,exe,action,report=print):
    def blender(script,*args,blend=None):
        with (job/"render.log").open("ab") as log:
            cmd = [exe,"-b",str(blend) if blend else "--factory-startup","--disable-autoexec",
                   "--python-exit-code","1","-P",str(ROOT/script),"--",*map(str,args)]
            status = subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if status.returncode:
            with (job/"render.log").open("rb") as log:
                log.seek(max(0,log.seek(0,2)-5000))
                tail = log.read().lower()
            if script=="render_frames.py" and any(word in tail for word in
                    (b"out of memory",b"cuda error",b"optix error",b"device lost")):
                report("显卡渲染异常，正在用 CPU 补渲剩余帧")
                with (job/"render.log").open("ab") as log:
                    status = subprocess.run(cmd+["--cpu"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if status.returncode:
                raise RuntimeError("Blender 渲染失败，请查看任务目录的 render.log")
    config_file = job/"config.json"
    if action=="model":
        from model_recipe import design
        text=json.loads((job/"brief.json").read_bytes())["text"].strip()
        report("Codex 正在设计模型的结构和材质…")
        recipe=design(text)
        folder=job/"object"
        folder.mkdir()
        write(folder/"design.json",recipe)
        write(folder/"asset.json",dict(name=recipe["name"],prompt=text))
        report("Blender 正在建模并生成缩略图…")
        blender("model_builder.py",folder)
        with (folder/"model.glb").open("rb") as f:
            if f.read(4)!=b"glTF":
                raise ValueError("模型导出失败，未加入素材库。")
        for name in ("model.blend","thumbnail.png"):
            if not (folder/name).stat().st_size:
                raise ValueError("生成的模型文件不完整。")
        key="codex_"+uuid.uuid4().hex
        write(job/"result.json",dict(key=key,name=recipe["name"]))
        folder.rename(generated()/key)
        return
    if action=="rewrite":
        request=json.loads((job/"brief.json").read_bytes())
        report("Codex 正在优化描述，完成后可以继续修改。")
        write(job/"rewrite.json",{"text":copilot.rewrite(request["text"])})
        return
    if action in ("preview","layout"):
        request = json.loads((job/"brief.json").read_bytes())
        use_ai = request["codex"]
        report("Codex 正在选择场景与素材" if use_ai else "正在匹配本地场景")
        asset_id=request.get("asset_id")
        if asset_id:
            shot={"scene":"studio","weather":"sun"}
        else:
            if use_ai and request["seconds"]>30:
                report("Codex 正在规划整段镜头和骑行节奏")
                shot=copilot.plan(request["text"],CACHE,request["seconds"])
            else:
                shot = copilot.plan(request["text"],CACHE) if use_ai else local(request["text"])
        cfg = config(shot,request["seconds"],request["vertical"],request["quality"])
        if cfg["seconds"]>30 and action!="layout":
            raise ValueError("长视频请用工作台打开实时预览并加入渲染队列。")
        if cfg["scene"]=="ride":
            report("正在从 Poly Haven 获取并校验森林素材，首次下载需要一些时间")
            cfg["assets"] = prepare(CACHE,shot)
            write(job/"sources.json",cfg["assets"]["sources"])
        if asset_id:
            report("正在复用本地模型和贴图")
            if is_generated(asset_id):
                source=(generated()/asset_id/"model.glb").resolve(strict=True)
                if source.parent!=generated().resolve()/asset_id:
                    raise ValueError("素材位置无效。")
                # Keep a project-local copy independent of later library edits.
                shutil.copyfile(source,job/"subject.glb")
                provider="Local" if asset_id.startswith("local_") else "Codex"
                cfg["assets"]={"paths":{"subject":str(job/"subject.glb")},
                               "sources":{"subject":provider.lower()+"://model/"+asset_id},"provider":provider}
            else:
                cfg["assets"]=prepare(CACHE,subject=asset_id)
            write(job/"sources.json",cfg["assets"]["sources"])
        elif use_ai and cfg["scene"]=="studio":
            report("Codex 正在检索 Poly Haven 的物品模型")
            model = copilot.subject(request["text"],CACHE)
            if model:
                report("正在下载模型与贴图："+model)
                cfg["assets"] = prepare(CACHE,subject=model)
                write(job/"sources.json",cfg["assets"]["sources"])
        write(config_file,cfg)
    else:
        cfg = json.loads(config_file.read_bytes())
    scene = cfg["scene"]
    if action=="layout":
        report("正在准备可编辑的三维场景，不渲染视频")
        blender("build.py",job,"layout")
        if cfg.get("assets"):
            remember(job,cfg["assets"])
        return
    if scene!="ride":
        theme = cfg.get("theme") or {"sunset":"porcelain","snow":"porcelain","rain":"ink"}.get(cfg["weather"],"midnight")
        opts = ["--scene",scene,"--motion",cfg["motion"],"--seconds",cfg["seconds"],
                "--theme",theme,"--seed",cfg["seed"],"--out",job]
        name = "ribbon" if scene=="studio" else scene
        if scene=="studio" and cfg.get("assets"):
            path = Path(cfg["assets"]["paths"]["subject"])
            name = path.stem
            opts.insert(0,str(path))
        if action!="preview":
            report("正在渲染"+SCENES[scene])
            blender("orbitforge.py",*opts,"--size",f"{cfg['width']}x{cfg['height']}",
                    "--samples",cfg["samples"],"--blend","--exposure",cfg["exposure"],
                    "--pitch",cfg["pitch"])
            return
    if action=="preview":
        def preview():
            if scene=="ride":
                report("正在搭建森林、绑定自行车和试拍三个时间点")
                blender("build.py",job,"preview")
            else:
                report("正在生成构图预览")
                blender("orbitforge.py",*opts,"--size","360x640" if cfg["height"]>cfg["width"] else "640x360",
                        "--samples",4,"--still","--seed",cfg["seed"],"--exposure",cfg["exposure"],
                        "--pitch",cfg["pitch"])
                (job/(name+".png")).replace(job/"preview0.png")
        preview()
        if use_ai:
            images = [job/f"preview{i}.png" for i in range(3 if scene=="ride" else 1)]
            for n in range(2):
                report("Codex 正在检查曝光和画面构图")
                review = copilot.review(images)
                write(job/f"review{n}.json",review)
                if review["quality"]=="pass":
                    break
                if n:
                    raise ValueError("自动检查未通过，请查看预览并重新调整描述。")
                repair(cfg,review)
                write(config_file,cfg)
                report("正在修正预览")
                preview()
        return
    if (job/"ride.mp4").exists():
        raise FileExistsError("视频已存在，请打开任务目录")
    if not (job/"final.blend").exists():
        report("正在打包三维场景与运动轨迹")
        blender("build.py",job,"final")
    from foley import synth
    report("正在合成车轮声与风声")
    synth(json.loads((job/"motion.json").read_bytes()),cfg["fps"],job/"ride.wav")
    report("正在逐帧渲染，完成后自动合成视频")
    blender("render_frames.py",blend=job/"final.blend")


if __name__=="__main__":
    job = Path(sys.argv[1]).resolve()
    def status(message):
        write(job/"status.json",{"message":message})
    try:
        run(job,sys.argv[2],sys.argv[3],status)
        status("完成")
    except Exception as exc:
        status(str(exc)[:180])
        raise
