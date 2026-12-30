"""Shared edit vocabulary and project-owned asset snapshots. No Blender dependency."""
import copy
from pathlib import Path
import re
import shutil

STYLES={"natural":"自然写实","cinema":"电影质感","sport":"运动相机","clear":"清新通透","dark":"暗调氛围"}
WEATHER={"sun":"晴天","mist":"薄雾","rain":"下雨","snow":"飘雪","sunset":"落日"}
LIGHT={"day":"白天","morning":"清晨","dusk":"黄昏","night":"夜晚"}
FINISH={"base":"原始材质","metal":"金属","wood":"木材","ceramic":"陶瓷","rubber":"橡胶"}
# roughness, metallic, base colour in linear RGB
SURFACES={"metal":(.22,.9,(.48,.55,.64)),"wood":(.59,0,(.36,.13,.036)),
          "ceramic":(.16,0,(.83,.8,.72)),"rubber":(.78,0,(.027,.036,.04))}
GRADES={"natural":(1.,1.,1.),"cinema":(1.12,1.,.85),"sport":(1.06,1.08,1.12),
        "clear":(1.06,1.14,1.14),"dark":(.56,.65,.8)}
TIMES={"day":(1.,1.,1.),"morning":(1.1,.91,.72),"dusk":(1.25,.58,.3),"night":(.17,.26,.46)}
PLANTS=("grass","fern","conifer","Canopy")
PRECIP=("Precipitation","Layer")


def look(weather):
    return dict(style="natural",weather=weather,time="dusk" if weather=="sunset" else "day",
                sun=0,fog=1.,wind=.45,density=1.,focus=False,rays=False,blur=False)


def palette(opt):
    return tuple(a*b for a,b in zip(GRADES[opt["style"]],TIMES[opt["time"]]))


def visible(name,opt):
    if name.startswith(PLANTS) and opt["density"]<1:
        import zlib
        return zlib.crc32(name.encode())%1000<opt["density"]*1000
    return True


def resource(root,key):
    if not re.fullmatch(r"[0-9a-f]{64}",key):
        raise ValueError("素材编号无效")
    return Path(root)/"resources"/key


def snapshot(project,target,edits):
    keys={obj.get(field) for obj in edits.get("objects",{}).values() if not obj.get("hidden")
          for field in ("model","texture")}
    keys.add(edits.get("sky"))
    for key in keys-{None}:
        src=resource(project,key)
        dst=resource(target,key)
        dst.mkdir(parents=True,exist_ok=True)
        for path in src.iterdir():
            if path.is_file() and path.suffix.lower() in (".glb",".jpg",".png",".hdr",".exr",".jpeg"):
                shutil.copyfile(path,dst/path.name)


def describe(text,selected,opt):
    """Constrain the model to relative edits. It never supplies file names or Python."""
    import copilot
    fields={k:["keep",*v] for k,v in (("weather",WEATHER),("time",LIGHT),("style",STYLES),("finish",FINISH))}
    for k in ("brightness","zoom","fog","wind","density","size","height"):
        fields[k]=["keep","more","less"]
    for k in ("focus","rays","blur"):
        fields[k]=["keep","on","off"]
    fields["move"]=["keep","left","right","up","down","delete"]
    import json
    return copilot.call("Turn the request into minimal changes to an existing Blender scene. "
        "No tools. Leave every unrelated setting at keep. height is camera elevation. "
        "Use move/size/finish only for the selected object. Never delete unless explicitly requested. "
        "rays is volumetric sunlight. Output only the permitted values. Input data: "
        +json.dumps(dict(request=text,selected=selected,settings=opt),ensure_ascii=False),fields)


def revised(edits,cmd,selected):
    e=copy.deepcopy(edits)
    opt=e["look"]
    for k in ("weather","time","style"):
        if cmd[k]!="keep":
            opt[k]=cmd[k]
    if cmd["weather"]=="sunset" and cmd["time"]=="keep":
        opt["time"]="dusk"
    for k in ("focus","rays","blur"):
        if cmd[k]!="keep":
            opt[k]=cmd[k]=="on"
    for key,target,field,amount,lo,hi in [
        ("brightness",e,"ev",.35,-1.8,1.8),("zoom",e,"zoom",.15,.68,1.95),
        ("height",e,"lift",.24,-4,4),("fog",opt,"fog",.4,0,3),
        ("density",opt,"density",.25,.25,2),("wind",opt,"wind",.3,0,1.5)]:
        if cmd[key]!="keep":
            target[field]=min(hi,max(lo,target.get(field,0)+amount*(1 if cmd[key]=="more" else -1)))
    if any(cmd[k]!="keep" for k in ("move","size","finish")):
        if not selected:
            raise ValueError("请先在画面里选中要修改的物体。")
        obj=e["objects"].setdefault(selected,{})
        if cmd["finish"]!="keep":
            obj["finish"]=cmd["finish"]
            obj.pop("texture",None)
        if cmd["size"]!="keep":
            obj["scale"]=min(25,max(.04,obj.get("scale",1)*(1.25 if cmd["size"]=="more" else .8)))
        op=cmd["move"]
        if op=="delete":
            obj["hidden"]=True
        elif op!="keep":
            delta=obj.setdefault("offset",[0,0,0])
            delta[0 if op in ("left","right") else 2]+=.25 if op in ("up","right") else -.25
    if e==edits:
        raise ValueError("未找到可应用的调整。可以试试修改天气、光照、镜头、植被或选中的物体。")
    return e


def extra_plant(name,opt):
    if opt["density"]<=1 or not name.startswith(PLANTS) or name.startswith("Canopy"):
        return None
    import zlib
    i=zlib.crc32(name.encode())
    if i%1000 >= (opt["density"]-1)*1000:
        return None
    return (.33+(i%31)*.02,.26+(i%17)*.04,.72+(i%21)*.01)


def wind_amount(name):
    return .026 if name.startswith(("conifer","Canopy")) else .12


def wind_phase(name):
    import zlib
    return (zlib.crc32(name.encode())%314)/50
