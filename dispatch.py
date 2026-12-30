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
import longform
import night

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
    c.execute("CREATE TABLE IF NOT EXISTS poweroff(uid TEXT PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS overnight(uid TEXT PRIMARY KEY)")
    return c


def rows():
    with db() as c:
        return c.execute("SELECT * FROM jobs ORDER BY created DESC").fetchall()


def update(uid,**values):
    values["updated"]=time.time()
    with db() as c:
        c.execute("UPDATE jobs SET "+",".join(k+"=?" for k in values)+" WHERE id=?",
                  [*values.values(),uid])


def enqueue(project,exe,edits,level,destination=VIDEOS,launch=True,bedtime=False,poweroff=False):
    project=Path(project).resolve()
    cfg=json.loads((project/"config.json").read_bytes())
    if not (project/"scene.blend").is_file():
        raise ValueError("请先准备三维预览")
    uid=uuid.uuid4().hex[:12]
    folder=Path(destination).resolve()/(time.strftime("%Y%m%d-%H%M%S")+"-"+uid[:5])
    cfg.update(quality(level,gpu(),cfg["height"]>cfg["width"]))
    cfg["bedtime"]=bool(bedtime)
    if cfg["seconds"]>30:
        longform.encoder()
    required=night.estimate(cfg)+2*(project/"scene.blend").stat().st_size
    if night.free(folder)<required:
        raise ValueError(f"磁盘空间不足，建议至少腾出 {required/night.GIB:.1f} GB 可用空间。")
    folder.mkdir(exist_ok=False,parents=True)
    cfg["edits"]=dict(edits)
    # Snapshot the project before returning control to the editor.
    shutil.copyfile(project/"scene.blend",folder/"input.blend")
    import changes
    changes.snapshot(project,folder,edits)
    longform.snapshot(cfg,folder)
    for f in ["motion.json","sources.json","brief.json"]:
        if (project/f).exists():
            shutil.copyfile(project/f,folder/f)
    write(folder/"config.json",cfg)
    brief=json.loads((project/"brief.json").read_bytes())
    title=brief["text"].strip().replace("\n"," ")[:24]+" · "+LEVELS[cfg["quality"]]
    if bedtime:
        title="☾ "+title
    now=time.time()
    with db() as c:
        c.execute("DELETE FROM poweroff")
        if bedtime:
            c.execute("INSERT INTO overnight VALUES (?)",(uid,))
        if bedtime and poweroff and launch and os.name=="nt":
            c.execute("INSERT INTO poweroff VALUES (?)",(uid,))
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (uid,now,title,str(folder),str(exe),"waiting",0,cfg["fps"]*cfg["seconds"],None,0,"",now))
    if launch:
        wake()
        if bedtime and poweroff and os.name=="nt":
            try:
                wake("watch",uid)
            except OSError:
                disarm()
                notify("OrbitForge","关机提醒未启动，完成后将保持开机")
    return uid,folder


def control(uid,action,launch=True):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM jobs WHERE id=?",(uid,)).fetchone()
        if not r:
            return
        signal=Path(r["folder"])/"pause.flag"
        if action=="pause" and r["state"] in ("working","waiting","retry"):
            c.execute("DELETE FROM poweroff")
            signal.touch()
            new="stopping" if r["state"]=="working" else "paused"
            c.execute("UPDATE jobs SET state=?,eta=NULL WHERE id=?",(new,uid))
        elif action=="resume" and r["state"] in ("paused","failed"):
            c.execute("DELETE FROM poweroff")
            signal.unlink(missing_ok=True)
            c.execute("UPDATE jobs SET state='waiting',attempts=0,notice='' WHERE id=?",(uid,))
    if launch:
        wake()


def wake(*args):
    options={"creationflags":HIDDEN} if os.name=="nt" else {"start_new_session":True}
    with (BASE/"Queue"/"dispatch.log").open("ab") as log:
        subprocess.Popen([sys.executable,"-X","utf8",str(Path(__file__).resolve()),*(args or ("worker",))],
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


def disarm(uid=None):
    with db() as c:
        if uid:
            c.execute("DELETE FROM poweroff WHERE uid=?",(uid,))
        else:
            c.execute("DELETE FROM poweroff")


def armed():
    with db() as c:
        row=c.execute("SELECT uid FROM poweroff").fetchone()
        return row[0] if row else None


def ready_to_stop(c,uid):
    if not c.execute("SELECT 1 FROM poweroff WHERE uid=?",(uid,)).fetchone():
        return False
    last=c.execute("SELECT id,state FROM jobs ORDER BY created DESC LIMIT 1").fetchone()
    if not last or last["id"]!=uid or last["state"]!="done":
        return False
    return not c.execute("SELECT 1 FROM jobs WHERE state!='done' LIMIT 1").fetchone()


def watch(uid):
    # This process only exists for an explicitly confirmed submission. Never respawn it on boot.
    def valid():
        with db() as c:
            return ready_to_stop(c,uid)
    try:
        while armed()==uid:
            if any(r["state"] in ("paused","failed","stopping") for r in rows()):
                notify("OrbitForge","队列含暂停或失败任务，已取消自动关机")
                return
            if valid():
                with night.awake(True):
                    if night.countdown(valid):
                        with db() as c:
                            c.execute("BEGIN IMMEDIATE")
                            if ready_to_stop(c,uid):
                                c.execute("DELETE FROM poweroff")
                                night.shutdown()
                return
            time.sleep(2)
    finally:
        disarm(uid)


def execute(row):
    folder=Path(row["folder"])
    uid=row["id"]
    cfg=json.loads((folder/"config.json").read_bytes())
    def report(text):
        update(uid,notice=text)
    def progress(n,text):
        update(uid,done=n,notice=text)
    try:
        with night.awake(cfg.get("bedtime")),night.Guard(folder,report,pending_night) as guard:
            guard.check()
            if cfg["scene"]=="ride" and not (folder/"ride.wav").is_file():
                from foley import synth
                report("正在合成连续骑行音效")
                tmp=folder/"audio.tmp"
                synth(json.loads((folder/"motion.json").read_bytes()),cfg["fps"],tmp,guard.check)
                tmp.replace(folder/"ride.wav")
            guard.check()
            if cfg["seconds"]>30:
                def render(first,last):
                    run_blender(row,folder,cfg,guard,first,last)
                longform.encode(folder,cfg,render,guard,progress)
            else:
                report("正在渲染")
                run_blender(row,folder,cfg,guard)
            if guard.pause.exists():
                raise night.Paused(guard.reason or "生成结束时收到暂停请求，继续后检查成片")
    except night.Paused as exc:
        disarm()
        update(uid,state="paused",eta=None,notice=str(exc))
        if guard.reason:
            notify("OrbitForge · 已暂停",guard.reason)
        return
    name="ride.mp4" if cfg["scene"]=="ride" else "video.mp4"
    if not (folder/name).is_file():
        raise RuntimeError("没有找到成片，请检查 render.log")
    update(uid,state="done",eta=0,done=row["total"],notice=name)
    notify("OrbitForge · 视频已完成",row["title"])


def pending_night():
    # Keep an earlier daytime job awake when a night job joins the queue behind it.
    with db() as c:
        return c.execute("""SELECT 1 FROM jobs JOIN overnight ON overnight.uid=jobs.id
                            WHERE jobs.state IN ('waiting','retry') LIMIT 1""").fetchone() is not None


def run_blender(row,folder,cfg,guard,first=None,last=None):
    uid=row["id"]
    final=folder/"final.blend"
    path=final if final.exists() else folder/"input.blend"
    rebuild=first and first>1 and cfg["scene"]=="ride"
    cmd=[row["exe"],"-b","--disable-autoexec","--factory-startup" if rebuild else str(path),"--python-exit-code","1",
         "-P",str(ROOT/"render_frames.py"),"--","--managed"]
    if first:
        cmd+=["--part",str(first),str(last),str(folder)]
        if rebuild:
            cmd.append("--rebuild")
    device=quality(cfg["quality"],gpu(),cfg["height"]>cfg["width"])["device"]
    if row["attempts"] or device=="cpu":
        cmd.append("--cpu")
    with (folder/"render.log").open("ab") as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=HIDDEN)
        progress=folder/"progress.json"
        while proc.poll() is None:
            try:
                record=json.loads(progress.read_bytes())
                if not first or first<=record["frame"]<=last:
                    update(uid,done=record["frame"],eta=record["eta"])
            except (OSError,ValueError):
                pass
            time.sleep(.5)
    guard.check()
    if proc.returncode:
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
                disarm()
                retry=row["attempts"]<1
                update(row["id"],state="retry" if retry else "failed",attempts=1,
                       eta=None,notice="切换 CPU 补渲" if retry else str(exc)[:140])
                if not retry:
                    notify("OrbitForge · 任务需要检查",str(exc)[:75])


if __name__=="__main__":
    if sys.argv[1]=="worker":
        work()
    elif sys.argv[1]=="watch":
        watch(sys.argv[2])
    else:
        toast(*sys.argv[2:4])
