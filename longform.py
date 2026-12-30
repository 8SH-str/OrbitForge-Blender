"""Bounded 30-second render batches. Blender never needs the video encoder package."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from movie import write
import night


def parts(seconds,fps):
    for second in range(0,seconds,30):
        yield second*fps+1,min(seconds,second+30)*fps


def snapshot(cfg,folder):
    """Copy the exact set of ride assets including glTF sidecars for later cells."""
    if cfg["scene"]!="ride" or cfg["seconds"]<=30:
        return
    def copy(path,role):
        if isinstance(path,dict):
            return {key:copy(value,role) for key,value in path.items()}
        src=Path(path).resolve(strict=True)
        dest=folder/"route"/role/src.name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
        if src.suffix.lower()==".gltf":
            doc=json.loads(src.read_bytes())
            for entry in doc.get("images",[])+doc.get("buffers",[]):
                uri=entry.get("uri","")
                if not uri or uri.startswith("data:"):
                    continue
                if not re.fullmatch(r"(textures/)?[a-zA-Z0-9_.-]+\.(jpg|png|bin|jpeg)",uri):
                    raise ValueError("骑行模型引用无效")
                target=dest.parent/uri
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(src.parent/uri,target)
        return str(dest)
    paths=cfg["assets"]["paths"]
    cfg["assets"]["paths"]={key:copy(value,key) for key,value in paths.items()
                             if key in {"sky","fern","grass","rocks","conifer","track","floor","bark"}}


def encoder():
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError,RuntimeError):
        exe=shutil.which("ffmpeg")
        if not exe:
            raise ValueError("长视频需要安装 requirements.txt 中的 imageio-ffmpeg")
        return exe


def fingerprint(path):
    h=hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda:src.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def cached(path,key):
    try:
        info=json.loads(path.with_suffix(".json").read_bytes())
        return info["key"]==key and info["digest"]==fingerprint(path)
    except (OSError,ValueError,KeyError,TypeError):
        return False


def command(root,*args):
    with (root/"render.log").open("ab") as log:
        result=subprocess.run([encoder(),"-nostdin","-v","error","-xerror","-y",*map(str,args)],
                              cwd=root,stdout=subprocess.PIPE,stderr=log,creationflags=night.HIDDEN)
    if result.returncode:
        raise RuntimeError("视频编码或校验失败，请检查磁盘空间和 render.log")
    return result.stdout


def publish(root,tmp,dest,key,count,audio=False):
    # Decode to a null sink before discarding the more expensive source.
    streams=["-map","0:v:0"]
    if audio:
        streams+=["-map","0:a:0"]
    progress=command(root,"-progress","pipe:1","-i",tmp,*streams,"-fps_mode","passthrough",
                     "-f","null","-")
    frames=re.findall(rb"frame=(\d+)",progress)
    if not frames or int(frames[-1])!=count:
        raise RuntimeError("视频帧数异常，已保留可恢复的进度")
    digest=fingerprint(tmp)
    tmp.replace(dest)
    write(dest.with_suffix(".json"),dict(key=key,digest=digest,frames=count))


def encode(root,cfg,render,guard,progress):
    fps=cfg["fps"]
    ranges=list(parts(cfg["seconds"],fps))
    total=cfg["seconds"]*fps
    ride=cfg["scene"]=="ride"
    final=root/("ride.mp4" if ride else "video.mp4")
    identity=fingerprint(root/"config.json")
    chunks=root/"segments"
    chunks.mkdir(exist_ok=True)
    files=[chunks/f"part{i:04d}.mp4" for i in range(len(ranges))]
    tmp=chunks/"encoding.mp4"
    if not cached(final,identity):
        for i,(first,last) in enumerate(ranges):
            guard.check()
            target=files[i]
            key=f"{identity}/{first}-{last}"
            label=f"第 {i+1} / {len(ranges)} 段"
            if not cached(target,key):
                progress(first-1,label+" · 正在准备场景")
                render(first,last)
                guard.check()
                progress(last,label+" · 正在压缩和检查")
                command(root,"-framerate",fps,"-start_number",first,
                        "-i",root/"frames"/"frame%06d.png","-frames:v",last-first+1,
                        "-an","-pix_fmt","yuv420p","-c:v","libx264","-preset","veryfast",
                        "-crf",17,"-bf",0,"-video_track_timescale",fps*1000,tmp)
                publish(root,tmp,target,key,last-first+1)
            # Only remove files owned by this exact frame interval.
            for frame in range(first,last+1):
                (root/"frames"/f"frame{frame:06d}.png").unlink(missing_ok=True)
            progress(last,label+" · 已保存")
        guard.check()
        progress(total,"正在合并整段视频并校验帧数")
        playlist=chunks/"join.txt"
        playlist.write_text("".join(f"file '{item.name}'\n" for item in files),encoding="ascii")
        sound=["-i",root/"ride.wav","-c:a","aac","-b:a","192k"] if ride else []
        command(root,"-f","concat","-safe","1","-i",playlist,*sound,"-c:v","copy",
                "-movflags","+faststart",tmp)
        publish(root,tmp,final,identity,total,ride)
    for path in files:
        path.unlink(missing_ok=True)
        path.with_suffix(".json").unlink(missing_ok=True)
    (chunks/"join.txt").unlink(missing_ok=True)
    return final
