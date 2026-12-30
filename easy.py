"""A short path from a sentence to a preview and an approved render."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from movie import SCENES,write
from studio import locate

ROOT = Path(__file__).resolve().parent
BG, CARD, MINT, WHITE, MUTED = "#101720","#1a2734","#78e5bf","#f2f6fa","#b1c6d5"
SUGGEST = {
    "林间骑行":"第一人称骑山地车穿过清晨的薄雾森林，快速下坡，能看见车把。",
    "汽车环绕":"环绕拍摄一辆青色跑车，展台灯光柔和。",
    "建筑漫游":"夕阳下，沿着水边拱廊慢慢推进。",
    "产品展示":"暖色陶瓷花瓶产品转台展示。"
}


class Easy:
    def __init__(self,root):
        self.root = root
        root.title("OrbitForge 3    ·    轻松创作")
        root.configure(bg=BG)
        root.minsize(860,590)
        root.geometry("958x642")
        root.option_add("*Font",("Microsoft YaHei UI",10))
        self.worker = self.job = self.approved = None
        self.state = tk.StringVar(value="先看预览，满意后再制作完整视频。")
        self.tool = tk.StringVar(value=locate())
        self.base = tk.StringVar(value=str(ROOT/"renders"))
        self.ai = tk.BooleanVar(value=bool(shutil.which("codex")))
        self.vertical = tk.BooleanVar()
        self.duration = tk.IntVar(value=6)
        self.quality = tk.StringVar(value="normal")
        self.status_file = None
        header = self.row(root)
        self.label(header,"OrbitForge   /   轻松创作",18,WHITE).pack(side="left")
        self.button(header,"高级工作台",self.advanced).pack(side="right")
        self.button(header,"设置",self.settings).pack(side="right",padx=6)
        middle = self.row(root,True)
        self.left = left = tk.Frame(middle,bg=BG)
        left.pack(side="left",fill="both",expand=True)
        self.right = right = tk.Frame(middle,bg=CARD,width=382)
        right.pack(side="right",fill="y",padx=4)
        right.pack_propagate(False)
        self.label(left,"01    想拍什么？",13,WHITE).pack(anchor="w",pady=(4,7))
        self.desc = tk.Text(left,wrap="char",height=4,width=40,relief="flat",bg=CARD,
                            fg=WHITE,insertbackground=MINT,padx=12,pady=10,undo=True)
        self.desc.pack(fill="x",padx=(0,12))
        self.example("林间骑行")
        choices = tk.Frame(left,bg=BG)
        choices.pack(fill="x",pady=7)
        for label in SUGGEST:
            self.button(choices,label,lambda l=label:self.example(l)).pack(side="left",padx=(0,5))
        self.label(left,"02    准备在哪里看？",13,WHITE).pack(anchor="w",pady=(12,4))
        self.radio(left,self.vertical,[("电脑 · 横屏",False),("手机 · 竖屏",True)])
        self.label(left,"03    拍多久？",13,WHITE).pack(anchor="w",pady=(12,4))
        self.radio(left,self.duration,[("6 秒试拍",6),("12 秒",12),("20 秒",20),("30 秒",30)])
        tk.Checkbutton(left,text="请 Codex 选景并检查预览",variable=self.ai,fg=MINT,
                       selectcolor=BG,activebackground=BG,activeforeground=WHITE,
                       bg=BG).pack(anchor="w",pady=(13,1))
        self.label(left,"开启会发送描述和预览图，使用 Codex 额度。\n关闭则本地匹配。森林素材首次从 Poly Haven 联网下载。",9).pack(anchor="w")
        self.label(right,"镜头预览",13,WHITE).pack(anchor="w",padx=17,pady=(15,4))
        self.picture = tk.Label(right,bg=CARD)
        self.picture.pack(expand=True)
        self.subtitle = self.label(right,"示例画面  ·  还没开始渲染",10)
        self.subtitle.pack(pady=6)
        self.show(ROOT/"docs"/"ride.png")
        self.frames = tk.Frame(right,bg=CARD)
        self.frames.pack(pady=(2,15))
        bottom = self.row(root)
        self.button(bottom,"继续上次骑行",self.resume).pack(side="left")
        self.button(bottom,"打开文件夹",self.folder).pack(side="left",padx=5)
        self.finish = self.button(bottom,"生成视频",self.render,True)
        self.finish.pack(side="right")
        self.finish.config(state="disabled")
        self.preview = self.button(bottom,"先看预览",self.try_shot,True)
        self.preview.pack(side="right",padx=8)
        self.stop = self.button(bottom,"停止",self.cancel)
        self.stop.pack(side="right")
        self.stop.config(state="disabled")
        self.info = tk.Label(root,bg=BG,fg=MINT,textvariable=self.state,anchor="w",
                             justify="left",wraplength=880,height=2)
        self.info.pack(fill="x",padx=22,pady=(0,8))
        root.protocol("WM_DELETE_WINDOW",self.close)

    def row(self,parent,grow=False):
        box = tk.Frame(parent,bg=BG)
        box.pack(fill="both" if grow else "x",expand=grow,padx=20,pady=8)
        return box

    def label(self,parent,text,size=10,color=MUTED):
        return tk.Label(parent,text=text,fg=color,bg=parent["bg"],justify="left",
                        font=("Microsoft YaHei UI",size))

    def button(self,parent,text,fn,primary=False):
        return tk.Button(parent,text=text,command=fn,cursor="hand2",relief="flat",bd=0,
                         bg=MINT if primary else "#293b4c",fg=BG if primary else WHITE,
                         disabledforeground="#74858e",activebackground="#9bedd6",padx=11,pady=7)

    def radio(self,parent,var,choices):
        strip = tk.Frame(parent,bg=BG)
        strip.pack(anchor="w")
        for text,value in choices:
            tk.Radiobutton(strip,text=text,variable=var,value=value,indicatoron=False,
                           bg="#203141",selectcolor="#206553",fg=WHITE,activebackground="#28624e",
                           activeforeground=WHITE,bd=0,padx=11,pady=6,relief="flat",
                           cursor="hand2").pack(side="left",padx=(0,5))

    def show(self,path):
        image = tk.PhotoImage(file=str(path))
        self.image = image.subsample(max(1,(image.width()+359)//360,(image.height()+335)//336))
        self.picture.config(image=self.image)

    def example(self,label):
        self.desc.delete("1.0","end")
        self.desc.insert("end","几何圆环产品转台展示" if label=="产品展示" and not self.ai.get() else SUGGEST[label])

    def advanced(self):
        subprocess.Popen([sys.executable,str(ROOT/"studio.py")],cwd=ROOT)

    def settings(self):
        window = tk.Toplevel(self.root)
        window.title("设置")
        window.configure(bg=BG)
        for key,var,fn in [("Blender 程序",self.tool,filedialog.askopenfilename),
                           ("保存到",self.base,filedialog.askdirectory)]:
            row = self.row(window)
            self.label(row,key).pack(anchor="w")
            ttk.Entry(row,textvariable=var,width=52).pack(side="left")
            self.button(row,"选择",lambda v=var,f=fn:v.set(f() or v.get())).pack(side="right")
        self.label(window,"画面清晰度").pack(anchor="w",padx=20)
        self.radio(self.row(window),self.quality,[("快速", "draft"),("标准 · 推荐","normal"),("高清 · 较慢","high")])
        self.button(window,"完成",window.destroy,True).pack(pady=12)

    def brief(self):
        return dict(text=self.desc.get("1.0","end").strip(),codex=self.ai.get(),
                    seconds=self.duration.get(),vertical=self.vertical.get(),quality=self.quality.get())

    def ready(self):
        if self.worker:
            return False
        if not Path(self.tool.get()).is_file():
            path = filedialog.askopenfilename(title="首次使用，请找到 Blender 的 blender.exe")
            if not path:
                return False
            self.tool.set(path)
        return True

    def try_shot(self):
        if not self.ready():
            return
        brief = self.brief()
        if not brief["text"]:
            self.state.set("写一句想拍的画面，或者点击一个例子。")
            return
        try:
            parent = Path(self.base.get()).resolve()
            parent.mkdir(exist_ok=True,parents=True)
            self.job = Path(tempfile.mkdtemp(prefix="Movie-",dir=parent))
            write(self.job/"brief.json",brief)
            self.approved = None
            self.start("preview")
        except OSError as e:
            self.state.set(str(e))

    def render(self):
        if self.approved!=self.brief():
            self.state.set("描述或设置已改变，请再点一次「先看预览」。")
        elif self.ready():
            self.start("final")

    def resume(self):
        if not self.ready():
            return
        selected = filedialog.askdirectory(title="选择你自己生成的骑行任务文件夹",initialdir=self.base.get())
        if not selected:
            return
        job = Path(selected)
        if not all((job/k).is_file() for k in ("final.blend","motion.json","config.json","brief.json")):
            self.state.set("没有找到骑行工程。请选中包含 final.blend 的任务目录。")
            return
        if (job/"ride.mp4").exists():
            self.state.set("此任务已完成，视频就在该目录里。")
            return
        self.job = job
        self.approved = None
        self.start("final")

    def start(self,action):
        self.action = action
        self.state.set("准备中…")
        self.status_file = self.job/"status.json"
        write(self.status_file,{"message":"准备中…"})
        with (self.job/"worker.log").open("ab") as log:
            self.worker = subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"movie.py"),
                               str(self.job),self.tool.get(),action],cwd=ROOT,stdout=log,
                               stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.preview.config(state="disabled")
        self.finish.config(state="disabled")
        self.stop.config(state="normal")
        self.root.after(400,self.poll)

    def poll(self):
        try:
            msg = json.loads(self.status_file.read_bytes())["message"]
            if self.action=="final" and (self.job/"frames").is_dir():
                cfg = json.loads((self.job/"config.json").read_bytes())
                count = len(list((self.job/"frames").glob("frame*.png")))
                msg += f"  ·  {count} / {cfg['seconds']*cfg['fps']}"
            self.state.set(msg)
        except (OSError,ValueError):
            pass
        if self.worker.poll() is None:
            self.root.after(500,self.poll)
            return
        code = self.worker.returncode
        self.worker = None
        self.preview.config(state="normal")
        self.stop.config(state="disabled")
        if code:
            self.state.set("任务停止或失败。"+self.state.get()+"  可打开文件夹查看日志。")
            return
        if self.action=="preview":
            self.approved = json.loads((self.job/"brief.json").read_bytes())
            cfg = json.loads((self.job/"config.json").read_bytes())
            self.show(self.job/"preview0.png")
            self.subtitle.config(text=f"{SCENES[cfg['scene']]}   ·   {cfg['seconds']} 秒   ·   "+("横屏" if cfg["width"]>cfg["height"] else "竖屏"))
            for widget in self.frames.winfo_children():
                widget.destroy()
            if cfg["scene"]=="ride":
                for i,label in enumerate(["开头","途中","结尾"]):
                    self.button(self.frames,label,lambda j=i:self.show(self.job/f"preview{j}.png")).pack(side="left",padx=3)
            self.finish.config(state="normal")
            self.state.set("预览完成。满意就点「生成视频」，也可以改描述后再试。")
        else:
            self.state.set("视频已保存，点击「打开文件夹」查看。")

    def folder(self):
        folder = self.job or Path(self.base.get()).resolve()
        folder.mkdir(exist_ok=True,parents=True)
        if os.name=="nt":
            os.startfile(str(folder))
        else:
            subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open",str(folder)])

    def cancel(self):
        if self.worker and self.worker.poll() is None:
            if os.name=="nt":
                subprocess.run(["taskkill","/T","/F","/PID",str(self.worker.pid)],
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                self.worker.terminate()

    def close(self):
        if self.worker and not messagebox.askyesno("退出","停止本次生成并关闭工作台？"):
            return
        self.cancel()
        self.root.destroy()


if __name__=="__main__":
    app = tk.Tk()
    Easy(app)
    app.mainloop()
