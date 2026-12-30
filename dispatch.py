"""Persistent single-GPU render queue, independent of the desktop window."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

from library import BASE,VIDEOS,LEVELS,connect
from movie import write

ROOT=Path(__file__).resolve().parent
HIDDEN=getattr(subprocess,"CREATE_NO_WINDOW",0)
STATES={"waiting":"排队中","working":"正在生成","stopping":"本帧结束后暂停","paused":"已暂停",
        "done":"已完成","failed":"需要重试","retry":"自动恢复中"}
DEFAULT={"x":0,"y":0,"ev":0,"zoom":1}


def gpu():
    try:
        out=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.used,memory.total",
             "--format=csv,noheader,nounits"],stderr=subprocess.DEVNULL,creationflags=HIDDEN,timeout=4)
        name,used,total=out.decode().splitlines()[0].split(", ")
        return name,int(used),int(total)
    except (OSError,subprocess.SubprocessError,ValueError,IndexError):
        return None


def quality(request,info,vertical):
    free=info[2]-info[1] if info else 4096
    # Choose a default from live headroom. Explicit user choices keep their dimensions.
    level=request or ("draft" if free<2400 else "normal" if free<9300 else "high")
    w,h,s={"draft":(768,432,5),"normal":(1280,720,16),"high":(1920,1080,40)}[level]
    if free<2200:
        s=max(4,s//2)
    if vertical:
        w,h=h,w
    return dict(width=w,height=h,samples=s,quality=level,device="cpu" if free<1100 else "auto")


def db():
    c=connect()
    c.execute("""CREATE TABLE IF NOT EXISTS jobs(
      id TEXT PRIMARY KEY, created REAL, title TEXT, folder TEXT, exe TEXT, state TEXT,
      done INTEGER, total INTEGER, eta REAL, attempts INTEGER, notice TEXT, updated REAL)""")
    return c


def rows():
    with db() as c:
        return c.execute("SELECT * FROM jobs ORDER BY created DESC").fetchall()


def update(uid,**values):
    values["updated"]=time.time()
    with db() as c:
        c.execute("UPDATE jobs SET "+",".join(k+"=?" for k in values)+" WHERE id=?",
                  [*values.values(),uid])


def enqueue(project,exe,edits,level,destination=VIDEOS,launch=True):
    project=Path(project).resolve()
    cfg=json.loads((project/"config.json").read_bytes())
    if not (project/"scene.blend").is_file():
        raise ValueError("请先准备三维预览")
    uid=uuid.uuid4().hex[:12]
    folder=Path(destination).resolve()/(time.strftime("%Y%m%d-%H%M%S")+"-"+uid[:5])
    folder.mkdir(exist_ok=False,parents=True)
    cfg.update(quality(level,gpu(),cfg["height"]>cfg["width"]))
    cfg["edits"]=dict(edits)
    # Snapshot the project before returning control to the editor.
    shutil.copyfile(project/"scene.blend",folder/"input.blend")
    import changes
    changes.snapshot(project,folder,edits)
    for f in ["motion.json","sources.json","brief.json"]:
        if (project/f).exists():
            shutil.copyfile(project/f,folder/f)
    write(folder/"config.json",cfg)
    brief=json.loads((project/"brief.json").read_bytes())
    title=brief["text"].strip().replace("\n"," ")[:24]+" · "+LEVELS[cfg["quality"]]
    now=time.time()
    with db() as c:
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (uid,now,title,str(folder),str(exe),"waiting",0,cfg["fps"]*cfg["seconds"],None,0,"",now))
    if launch:
        wake()
    return uid,folder


def control(uid,action,launch=True):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM jobs WHERE id=?",(uid,)).fetchone()
        if not r:
            return
        signal=Path(r["folder"])/"pause.flag"
        if action=="pause" and r["state"] in ("working","waiting","retry"):
            signal.touch()
            new="stopping" if r["state"]=="working" else "paused"
            c.execute("UPDATE jobs SET state=?,eta=NULL WHERE id=?",(new,uid))
        elif action=="resume" and r["state"] in ("paused","failed"):
            signal.unlink(missing_ok=True)
            c.execute("UPDATE jobs SET state='waiting',attempts=0,notice='' WHERE id=?",(uid,))
    if launch:
        wake()


def wake():
    options={"creationflags":HIDDEN} if os.name=="nt" else {"start_new_session":True}
    with (BASE/"Queue"/"dispatch.log").open("ab") as log:
        subprocess.Popen([sys.executable,"-X","utf8",str(Path(__file__).resolve()),"worker"],
                         stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT,**options)


def notify(title,body):
    # A non-modal, short-lived desktop notice works even when the main window is closed.
    try:
        subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"notify",title,body],
                         creationflags=HIDDEN,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError:
        pass


def toast(title,body):
    import tkinter as tk
    w=tk.Tk()
    w.overrideredirect(True)
    w.configure(bg="#182631")
    w.attributes("-topmost",True)
    w.geometry(f"395x96+{w.winfo_screenwidth()-420}+{w.winfo_screenheight()-185}")
    tk.Label(w,text=title,bg="#182631",fg="#71e5be",font=("Microsoft YaHei UI",11,"bold")).pack(anchor="w",padx=18,pady=(10,0))
    tk.Label(w,text=body,bg="#182631",fg="white",wraplength=350,justify="left").pack(anchor="w",padx=18)
    w.bind("<Button-1>",lambda e:w.destroy())
    w.after(7000,w.destroy)
    w.mainloop()


def execute(row):
    folder=Path(row["folder"])
    uid=row["id"]
    if (folder/"pause.flag").exists():
        update(uid,state="paused")
        return
    cfg=json.loads((folder/"config.json").read_bytes())
    if cfg["scene"]=="ride" and not (folder/"ride.wav").is_file():
        from foley import synth
        synth(json.loads((folder/"motion.json").read_bytes()),cfg["fps"],folder/"ride.wav")
    final=folder/"final.blend"
    path=final if final.exists() else folder/"input.blend"
    cmd=[row["exe"],"-b","--disable-autoexec",str(path),"--python-exit-code","1",
         "-P",str(ROOT/"render_frames.py"),"--","--managed"]
    device=quality(cfg["quality"],gpu(),cfg["height"]>cfg["width"])["device"]
    if row["attempts"] or device=="cpu":
        cmd.append("--cpu")
    with (folder/"render.log").open("ab") as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=HIDDEN)
        progress=folder/"progress.json"
        while proc.poll() is None:
            try:
                record=json.loads(progress.read_bytes())
                update(uid,done=record["frame"],eta=record["eta"])
            except (OSError,ValueError):
                pass
            time.sleep(.5)
    name="ride.mp4" if cfg["scene"]=="ride" else "video.mp4"
    if not proc.returncode and (folder/name).is_file():
        update(uid,state="done",eta=0,done=row["total"],notice=name)
        notify("OrbitForge · 视频已完成",row["title"])
    elif (folder/"pause.flag").exists():
        count=len(list((folder/"frames").glob("frame*.png")))
        update(uid,state="paused",done=count,eta=None)
    else:
        raise RuntimeError(f"Blender 退出码 {proc.returncode}，详见 render.log")


def lock_worker(file):
    try:
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def work():
    with (BASE/"Queue"/"worker.lock").open("a+b") as lock:
        if not lock_worker(lock):
            return
        with db() as c:
            c.execute("UPDATE jobs SET state='waiting' WHERE state='working'")
            c.execute("UPDATE jobs SET state='paused' WHERE state='stopping'")
        while True:
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                row=c.execute("SELECT * FROM jobs WHERE state IN ('waiting','retry') ORDER BY created LIMIT 1").fetchone()
                if not row:
                    lock.close()
                    return
                c.execute("UPDATE jobs SET state='working',eta=NULL WHERE id=?",(row["id"],))
            try:
                execute(row)
            except Exception as exc:
                retry=row["attempts"]<1
                update(row["id"],state="retry" if retry else "failed",attempts=1,
                       eta=None,notice="切换 CPU 补渲" if retry else str(exc)[:140])
                if not retry:
                    notify("OrbitForge · 任务需要检查",str(exc)[:75])


if __name__=="__main__":
    if sys.argv[1]=="worker":
        work()
    else:
        toast(*sys.argv[2:4])
