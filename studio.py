"""OrbitForge Studio: local Chinese desktop queue, Python 3.10+ and Tk."""
import contextlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from director import interpret
from orbitforge import MOTIONS, options

ROOT = Path(__file__).resolve().parent
SCENES = {"car":"汽车展台", "gallery":"建筑漫游", "forest":"山林公路", "studio":"产品转台"}
MOVES = {"auto":"自动", "orbit":"环绕", "dolly":"推进", "crane":"升高", "pov":"第一人称"}
THEMES = {"midnight":"青蓝 · 日光", "porcelain":"暖红 · 夕阳", "ink":"紫色 · 暮色"}
DEFAULT_PROMPT = "环绕一辆青色跑车\n沿着建筑长廊缓缓推进\n第一人称穿过日落的森林公路"
BG, PANEL, FG, SOFT, MINT = "#10171f", "#1b2733", "#f4f6fa", "#b0c1cd", "#6ce1c1"


def locate():
    for path in [os.getenv("BLENDER_EXE"), shutil.which("blender"),
                 *[fr"C:\Program Files\Blender Foundation\Blender {v}\blender.exe"
                   for v in ["4.3","4.5","4.4"]]]:
        if path and Path(path).is_file():
            return path
    return ""


def inverse(table, value):
    return next(k for k,v in table.items() if value==v)


def command(spec):
    keys = "scene motion theme size seconds fps samples seed".split()
    argv = [arg for k in keys for arg in ("--"+k,str(spec[k]))]
    if spec["blend"]:
        argv.append("--blend")
    if spec["still"]:
        argv.append("--still")
    argv.extend(spec.get("models",[]))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            options(argv)
    except SystemExit:
        raise ValueError(buf.getvalue().splitlines()[-1]) from None
    return argv


class Studio:
    def __init__(self, root):
        self.root = root
        root.title("OrbitForge Studio    /    三维视频工作台")
        root.configure(bg=BG)
        root.minsize(840,640)
        root.geometry(f"980x{min(730,max(640,root.winfo_screenheight()-100))}")
        root.option_add("*Font", ("Microsoft YaHei UI",10))
        self.jobs, self.models = [], []
        self.proc = None
        self.blender = tk.StringVar(value=locate())
        self.out = tk.StringVar(value=str(ROOT/"renders"))
        self.status = tk.StringVar(value="选择模板，或在下方输入描述。批量任务按顺序渲染。")
        self.blend = tk.BooleanVar(value=True)
        self.still = tk.BooleanVar()
        self.fields = {}
        self.cards = {}
        self.images = []
        top = self.row(root)
        self.label(top,"OrbitForge   /   视频工作台",FG,16).pack(side="left")
        self.label(top,"BLENDER    •    本地渲染",MINT).pack(side="right")
        cards = self.row(root)
        for k,title in SCENES.items():
            image = tk.PhotoImage(file=str(ROOT/"docs"/(k+".png")))
            image = image.subsample(3 if k=="studio" else 4)
            self.images.append(image)
            b = tk.Button(cards, image=image, compound="top",text=title, relief="flat",
                          bg=PANEL,fg=FG,activebackground=MINT,cursor="hand2",
                          command=lambda value=k:self.choose(value))
            b.pack(side="left",fill="x",expand=True,padx=3)
            self.cards[k] = b
        settings = self.row(root)
        for key,title,values,default,width in [
            ("motion","镜头",list(MOVES.values()),"自动",10),
            ("theme","配色 / 天光",list(THEMES.values()),THEMES["midnight"],14),
            ("size","分辨率",["1280x720","1080x1920","1920x1080","768x432","512x512"],"1280x720",13),
            ("seconds","秒",None,"6",6),("fps","帧率",None,"24",6),
            ("samples","采样",None,"12",6),("seed","种子",None,"1",6)]:
            box = tk.Frame(settings,bg=BG)
            box.pack(side="left",expand=True,fill="x",padx=3)
            self.label(box,title,SOFT).pack(anchor="w")
            var = self.fields[key] = tk.StringVar(value=default)
            if values:
                widget = ttk.Combobox(box,values=values,width=width,textvariable=var,
                                      state="normal" if key=="size" else "readonly")
                if key=="motion":
                    self.motion = widget
            else:
                widget = ttk.Entry(box,width=width,textvariable=var)
            widget.pack(fill="x")
        tools = self.row(root)
        self.modelbtn = self.button(tools,"选择模型",self.files)
        self.button(tools,"清除模型",self.clear_files)
        for caption,var in [("保存工程",self.blend),("仅首帧 PNG",self.still)]:
            tk.Checkbutton(tools,text=caption,variable=var,fg=SOFT,bg=BG,selectcolor=PANEL,
                           activebackground=BG,activeforeground=FG).pack(side="left",padx=5)
        self.button(tools,"＋ 当前设置入队",lambda:self.enqueue(False),"right",True)
        prompt = self.row(root)
        self.text = tk.Text(prompt,height=3,bg=PANEL,fg=FG,insertbackground=FG,relief="flat",
                            padx=9,pady=5,width=48,undo=True)
        self.text.pack(side="left",fill="x",expand=True,padx=3)
        self.text.insert("1.0",DEFAULT_PROMPT)
        side = tk.Frame(prompt,bg=BG)
        side.pack(side="right",padx=6)
        self.label(side,"离线场景分类 · 每行一条",SOFT).pack()
        self.button(side,"识别描述并加入队列",lambda:self.enqueue(True))
        row = self.row(root)
        self.label(row,"渲染队列    /    双击可载入参数",SOFT).pack(side="left")
        self.button(row,"清空",lambda:self.remove(True),"right")
        self.button(row,"移除选中",lambda:self.remove(False),"right")
        self.queue = tk.Listbox(root, height=4, bg=PANEL,fg=FG,selectbackground="#306953",
                                relief="flat",activestyle="none",exportselection=False)
        self.queue.pack(fill="both",expand=True,padx=22,pady=3)
        self.queue.bind("<Double-Button-1>",self.load)
        for title,var,fn in [("Blender",self.blender,filedialog.askopenfilename),
                             ("输出目录",self.out,filedialog.askdirectory)]:
            row = self.row(root)
            self.label(row,title,SOFT,width=10).pack(side="left")
            ttk.Entry(row,textvariable=var).pack(side="left",expand=True,fill="x")
            self.button(row,"浏览",lambda v=var,f=fn:v.set(f() or v.get()))
        footer = self.row(root)
        self.button(footer,"开始渲染",self.start,"right",True)
        self.button(footer,"停止",self.stop,"right")
        tk.Label(footer,textvariable=self.status,fg=MINT,bg=BG,anchor="w",
                 wraplength=610,justify="left").pack(side="left",fill="x",expand=True)
        self.choose("car")
        root.protocol("WM_DELETE_WINDOW",self.close)

    def row(self,root):
        box = tk.Frame(root,bg=BG)
        box.pack(fill="x",padx=19,pady=4)
        return box

    def label(self,parent,text,color,size=10,**kwargs):
        return tk.Label(parent,text=text,font=("Microsoft YaHei UI",size),bg=BG,fg=color,**kwargs)

    def button(self,parent,title,fn,side="left",accent=False):
        b = tk.Button(parent,text=title,command=fn,relief="flat",cursor="hand2",
                      bg=MINT if accent else PANEL,fg=BG if accent else FG,padx=10,pady=2)
        b.pack(side=side,padx=3)
        return b

    def choose(self,scene):
        self.scene = scene
        for k,b in self.cards.items():
            b.config(bg=MINT if k==scene else PANEL,fg=BG if k==scene else FG)
        self.motion.config(values=[MOVES[k] for k in ("auto",*MOTIONS[scene])])
        self.fields["motion"].set(MOVES["auto"])

    def files(self):
        paths = filedialog.askopenfilenames(filetypes=[("3D","*.glb *.gltf *.obj *.stl")])
        if paths:
            self.models = list(paths)
            self.choose("studio")
            self.modelbtn.config(text=f"已选 {len(paths)} 个模型")

    def clear_files(self):
        self.models = []
        self.modelbtn.config(text="选择模型")

    def spec(self):
        s = {k:v.get() for k,v in self.fields.items()}
        s.update(scene=self.scene,blend=self.blend.get(),still=self.still.get())
        s["motion"] = inverse(MOVES,s["motion"])
        s["theme"] = inverse(THEMES,s["theme"])
        return s

    def enqueue(self,describe):
        if self.proc is not None:
            return
        try:
            lines = [l.strip() for l in self.text.get("1.0","end").splitlines() if l.strip()]
            if describe and not lines:
                raise ValueError("请先输入一行描述")
            batch = []
            for i,line in enumerate(lines if describe else [""]):
                s = self.spec()
                if describe:
                    s.update(motion="auto",seed=int(s["seed"])+i)
                    s.update(interpret(line))
                if s["motion"]=="auto":
                    s["motion"] = MOTIONS[s["scene"]][0]
                s["models"] = self.models.copy() if s["scene"]=="studio" else []
                command(s)
                batch.append(s)
            self.jobs.extend(batch)
            self.refresh()
            self.status.set(f"已加入 {len(batch)} 项。请核对场景和参数后开始渲染。")
        except ValueError as e:
            self.status.set(str(e))

    def refresh(self):
        self.queue.delete(0,"end")
        for i,s in enumerate(self.jobs,1):
            suffix = "PNG" if s["still"] else f"{s['seconds']}s · {s['fps']}fps"
            self.queue.insert("end",f"  {i:02d}    {SCENES[s['scene']]}    {MOVES[s['motion']]}    "
                              f"{THEMES[s['theme']]}    {s['size']}    {suffix}    "
                              f"种子 {s['seed']}    {len(s['models'])} 个导入模型")

    def remove(self,all_items):
        if self.proc is None:
            if all_items:
                self.jobs.clear()
            elif self.queue.curselection():
                self.jobs.pop(self.queue.curselection()[0])
            self.refresh()

    def load(self,event):
        if not self.queue.curselection():
            return
        s = self.jobs[self.queue.curselection()[0]]
        self.choose(s["scene"])
        for k,v in self.fields.items():
            v.set({"motion":MOVES,"theme":THEMES}.get(k,{}).get(s[k],s[k]))
        self.blend.set(s["blend"])
        self.still.set(s["still"])
        self.clear_files()
        if s["models"]:
            self.models = s["models"].copy()
            self.modelbtn.config(text=f"已选 {len(self.models)} 个模型")
        self.status.set("参数已载入。修改后可重新入队，原任务仍然保留。")

    def start(self):
        if self.proc is not None:
            return
        if not self.jobs:
            self.enqueue(False)
        if not self.jobs:
            return
        if not Path(self.blender.get()).is_file() or not self.out.get().strip():
            self.status.set("请先选择 Blender 可执行文件和输出目录。")
            return
        try:
            folder = Path(self.out.get()).resolve()
            folder.mkdir(parents=True,exist_ok=True)
            self.batch = Path(tempfile.mkdtemp(prefix="OrbitForge-",dir=folder))
            self.exe = str(Path(self.blender.get()).resolve())
            self.index, self.failures, self.cancelled = 0,0,False
            self.launch()
        except (OSError,ValueError) as e:
            self.status.set(str(e))

    def launch(self):
        if self.index==len(self.jobs) or self.cancelled:
            label = "已停止" if self.cancelled else f"已完成 {self.index-self.failures} 项，失败 {self.failures} 项"
            self.status.set(f"{label}  ·  {self.batch}")
            return
        s = self.jobs[self.index]
        self.queue.selection_clear(0,"end")
        self.queue.selection_set(self.index)
        self.queue.see(self.index)
        folder = self.batch/f"{self.index+1:03d}-{s['scene']}"
        self.log = folder.with_suffix(".log")
        args = [self.exe,"-b","--factory-startup","--python-exit-code","1","-P",
                str(ROOT/"orbitforge.py"),"--","--out",str(folder),*command(s)]
        with self.log.open("wb") as log:
            self.proc = subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT,
                                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.root.after(300,self.poll)

    def poll(self):
        if self.proc.poll() is None:
            with self.log.open("rb") as f:
                f.seek(max(0,self.log.stat().st_size-4096))
                frames = re.findall(rb"Fra:(\d+)",f.read())
            current = "第 "+frames[-1].decode()+" 帧" if frames else "准备中"
            self.status.set(f"任务 {self.index+1} / {len(self.jobs)}    {current}")
            self.root.after(500,self.poll)
            return
        if not self.cancelled:
            if self.proc.returncode:
                self.failures += 1
                self.queue.itemconfig(self.index,fg="#ff967f")
            else:
                self.queue.itemconfig(self.index,fg=MINT)
            self.index += 1
        self.proc = None
        try:
            self.launch()
        except (OSError,ValueError) as e:
            self.status.set(str(e))

    def stop(self):
        if self.proc is not None:
            self.cancelled = True
            self.proc.terminate()

    def close(self):
        if self.proc is not None:
            if not messagebox.askyesno("退出","停止当前任务并退出？"):
                return
            self.stop()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Studio(window)
    window.mainloop()
