"""Cooperative render protection. No persistent change to the power plan."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import threading
import time

GIB=1024**3
HOT=85
COOL=75
HIDDEN=getattr(subprocess,"CREATE_NO_WINDOW",0)


class Paused(Exception):
    pass


def temperature():
    try:
        value=subprocess.check_output(["nvidia-smi","--query-gpu=temperature.gpu",
            "--format=csv,noheader,nounits"],creationflags=HIDDEN,timeout=3,stderr=subprocess.DEVNULL)
        return int(value.splitlines()[0])
    except (OSError,subprocess.SubprocessError,ValueError,IndexError):
        return None


def estimate(cfg):
    # One active RGB PNG batch, compressed segments and final MP4, audio and headroom.
    pixels=cfg["width"]*cfg["height"]
    n=cfg["seconds"]
    return (GIB+min(n,30)*cfg["fps"]*(pixels*3+32768)+
            n*(int(pixels*2.2)+(176400 if cfg["scene"]=="ride" else 0)))


def free(folder):
    folder=Path(folder).resolve()
    while not folder.exists() and folder.parent!=folder:
        folder=folder.parent
    return shutil.disk_usage(folder).free


@contextmanager
def awake(enabled):
    fn=None
    if enabled and os.name=="nt":
        fn=ctypes.windll.kernel32.SetThreadExecutionState
        if not fn(0x80000001):
            raise RuntimeError("无法启用防睡眠，请检查系统电源设置")
    try:
        yield
    finally:
        if fn:
            fn(0x80000000)


class Guard:
    def __init__(self,folder,report,waiting=None):
        self.folder=Path(folder)
        self.hot=self.folder/"hot.flag"
        self.pause=self.folder/"pause.flag"
        self.report=report
        self.waiting=waiting
        self.stop=threading.Event()
        self.reason=""
        self.missing=0

    def sample(self):
        if self.pause.exists():
            return
        if free(self.folder)<GIB:
            self.halt("剩余空间不足 1 GB，请腾出空间再继续")
            return
        temp=temperature()
        if temp is None:
            self.missing+=1
            if self.hot.exists() and self.missing>=3:
                self.halt("降温期间无法读取温度，请检查显卡再继续")
            return
        self.missing=0
        if temp>=HOT and not self.hot.exists():
            self.hot.touch()
            self.report(f"显卡 {temp}°C · 当前帧后等待降温至 {COOL}°C")
        elif temp<=COOL and self.hot.exists():
            self.hot.unlink(missing_ok=True)
            self.report("显卡已降温，继续渲染")

    def halt(self,reason):
        self.reason=reason
        self.pause.touch()
        self.report(reason)

    def monitor(self):
        while not self.stop.wait(5):
            try:
                self.sample()
            except OSError:
                self.halt("磁盘状态异常，请检查输出目录")
                return
            try:
                if os.name=="nt" and self.waiting and self.waiting():
                    # A non-continuous request resets only the current idle timer.
                    ctypes.windll.kernel32.SetThreadExecutionState(1)
            except (OSError,sqlite3.Error):
                # A transient queue read failure must not stop thermal sampling.
                continue

    def check(self):
        while self.hot.exists() and not self.pause.exists():
            time.sleep(.5)
        if self.pause.exists():
            raise Paused(self.reason or "已暂停，继续时复用已完成的进度")

    def __enter__(self):
        self.hot.unlink(missing_ok=True)
        self.sample()
        self.thread=threading.Thread(target=self.monitor,daemon=True)
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.stop.set()
        self.thread.join()
        self.hot.unlink(missing_ok=True)


def countdown(valid,seconds=60):
    """Only reached by the one-shot watcher explicitly launched from the desktop."""
    import tkinter as tk
    root=tk.Tk()
    root.title("OrbitForge · 关机确认")
    root.attributes("-topmost",True)
    root.configure(bg="#182631")
    label=tk.Label(root,font=("Microsoft YaHei UI",14),bg="#182631",fg="white")
    label.pack(padx=32,pady=24)
    tk.Button(root,text="取消关机",font=("Microsoft YaHei UI",13),command=root.destroy,
              bg="#71e5be",width=18).pack(pady=(0,24))
    root.bind("<Escape>",lambda e:root.destroy())
    approved=False
    def tick(left):
        nonlocal approved
        if not valid():
            root.destroy()
        elif left<=0:
            approved=True
            root.destroy()
        else:
            label.config(text=f"队列已完成，{left} 秒后关机\n请保存其他程序里的工作")
            root.after(1000,tick,left-1)
    tick(seconds)
    root.mainloop()
    return approved


def shutdown():
    if os.name=="nt":
        exe=Path(os.environ["SystemRoot"])/"System32"/"shutdown.exe"
        subprocess.run([str(exe),"/s","/t","0"],check=True,creationflags=HIDDEN)
