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
from controls import BG, PANEL, BOX, EDGE, MINT, WHITE, MUTED, INK, Button, Toggle, font, icon, photo
from movie import SCENES,write
from studio import locate

ROOT = Path(__file__).resolve().parent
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
        root.minsize(910,650)
        root.geometry(f"{min(1152,root.winfo_screenwidth()-36)}x{min(752,root.winfo_screenheight()-94)}")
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
        self.cover = "林间骑行"
        self.old_ai=self.ai.get()
        self.path = None
        self.photo_job = None
        self.small = None
        self.mode = "idle"
        self.cards = {}
        self.buttons = []
        self.output = None
        self.stopped = False

        top = tk.Frame(root,bg=BG,height=64)
        top.pack(fill="x",padx=24)
        top.pack_propagate(False)
        mark=tk.Canvas(top,bg=BG,height=38,width=40,highlightthickness=0)
        mark.pack(side="left")
        for i in range(3):
            mark.create_arc(3+i*4,3+i*4,35-i*4,35-i*4,start=28+i*28,extent=286-i*20,
                            style="arc",width=2.5,outline=MINT)
        mark.create_oval(29,7,35,13,outline="",fill=MINT)
        self.label(top,"OrbitForge",21,WHITE,True).pack(side="left",padx=(6,14))
        tk.Frame(top,bg=EDGE,height=18,width=1).pack(side="left")
        self.label(top,"轻松创作",14,MUTED).pack(side="left",padx=14)
        for title,cmd,name,width in [
                ("设置",self.settings,"settings",76),("高级工作台",self.advanced,"tune",116),
                ("继续骑行",self.resume,"resume",102),("打开文件夹",self.folder,"folder",116)]:
            Button(top,title,cmd,width,36,"ghost",name,13).pack(side="right",padx=2)
        tk.Frame(root,height=1,bg=EDGE).pack(fill="x")
        body=tk.Frame(root,bg=BG)
        body.pack(fill="both",expand=True,padx=24,pady=(18,12))
        body.grid_columnconfigure(0,weight=0,minsize=368)
        body.grid_columnconfigure(1,weight=1)
        body.grid_rowconfigure(0,weight=1)
        self.left=left=tk.Frame(body,bg=PANEL,highlightthickness=1,highlightbackground=EDGE)
        left.grid(row=0,column=0,sticky="nsew")
        left.grid_propagate(False)
        left.columnconfigure(0,weight=1)
        left.rowconfigure(1,weight=3,minsize=84)
        left.rowconfigure(9,weight=1)
        def field(widget,row,top=0,bottom=0):
            widget.grid(row=row,column=0,sticky="nsew",padx=18,pady=(top,bottom))

        row=tk.Frame(left,bg=PANEL)
        field(row,0,14,9)
        self.label(row,"你想拍什么？",18,WHITE,True).pack(side="left")
        Button(row,"清空",self.clear,52,28,"ghost",size=13).pack(side="right")
        self.border=tk.Frame(left,bg=EDGE)
        field(self.border,1)
        self.desc=tk.Text(self.border,wrap="char",height=3,width=12,relief="flat",bg=BG,bd=0,
                          font=font(15),fg=WHITE,insertbackground=MINT,padx=12,pady=10,
                          selectbackground="#265e54",spacing2=5,spacing3=5,undo=True)
        self.desc.pack(fill="both",expand=True,padx=1,pady=1)
        self.desc.insert("1.0",SUGGEST[self.cover])
        self.desc.edit_modified(False)
        self.desc.bind("<<Modified>>",self.edited)
        self.desc.bind("<FocusIn>",lambda e:self.border.config(bg=MINT))
        self.desc.bind("<FocusOut>",lambda e:self.border.config(bg=EDGE))
        field(self.label(left,"画面方向",14,WHITE,True),2,16,6)
        field(self.options(left,self.vertical,[("电脑横屏",False,"monitor"),("手机竖屏",True,"phone")]),3)
        field(self.label(left,"视频时长",14,WHITE,True),4,16,6)
        field(self.options(left,self.duration,[(f"{s} 秒",s,"") for s in (6,12,20,30)]),5)
        field(tk.Frame(left,height=1,bg=EDGE),6,17,10)
        row=tk.Frame(left,bg=PANEL)
        field(row,7)
        self.label(row,"Codex 智能选景",15,WHITE,True).pack(side="left")
        Toggle(row,self.ai).pack(side="right")
        self.hint=self.label(left,"",12,MUTED)
        self.hint.config(wraplength=315)
        field(self.hint,8,3,3)
        self.actions=tk.Frame(left,bg=PANEL)
        field(self.actions,10,9,17)
        self.preview=Button(self.actions,"先看预览",self.try_shot,150,46,"primary","arrow",16)
        self.finish=Button(self.actions,"生成视频",self.render,148,46,"primary","play",16)
        self.stop=Button(self.actions,"停止任务",self.cancel,120,46,"normal","stop")
        self.watch=Button(self.actions,"播放成片",self.play,120,46,"primary","play",16)
        self.retry=Button(self.actions,"重新预览",self.try_shot,114,46,"normal")
        self.right=right=tk.Frame(body,bg=BG)
        right.grid(row=0,column=1,sticky="nsew",padx=(22,0))
        right.grid_columnconfigure(0,weight=1)
        right.grid_rowconfigure(1,weight=1)
        top=tk.Frame(right,bg=BG)
        top.grid(row=0,column=0,sticky="ew",pady=(0,9))
        self.caption=self.label(top,"林间骑行",18,WHITE,True)
        self.caption.pack(side="left")
        self.badge=self.label(top,"示例画面",12,MINT)
        self.badge.config(padx=9,pady=3,bg="#193630")
        self.badge.pack(side="left",padx=12)
        Button(top,"放大",self.expand,78,32,"ghost","expand",13).pack(side="right")
        self.stage=tk.Frame(right,bg="#080b0e",highlightthickness=1,highlightbackground=EDGE)
        self.stage.grid(row=1,column=0,sticky="nsew")
        self.picture=tk.Label(self.stage,bg="#080b0e",cursor="hand2",bd=0)
        self.picture.place(x=0,y=0,relwidth=1,relheight=1)
        self.picture.bind("<Button-1>",lambda e:self.expand())
        self.stage.bind("<Configure>",self.request_fit)
        self.stage.bind("<Destroy>",self.cancel_fit)
        details=tk.Frame(right,bg=BG,height=41)
        details.grid(row=2,column=0,sticky="ew",pady=(5,2))
        details.pack_propagate(False)
        self.subtitle=self.label(details,"",13)
        self.subtitle.pack(side="left")
        self.frames=tk.Frame(details,bg=BG)
        self.frames.pack(side="right")
        self.context=self.label(details,"点击下方场景可替换描述",12)
        self.context.pack(side="right")
        self.label(right,"试试这些场景",15,WHITE,True).grid(row=3,column=0,sticky="w",pady=(4,9))
        self.strip=strip=tk.Frame(right,bg=BG,height=120)
        strip.grid(row=4,column=0,sticky="ew")
        strip.grid_propagate(False)
        strip.rowconfigure(0,weight=1)
        for i,(label,filename) in enumerate(zip(SUGGEST,("ride","car","gallery","vase" if self.ai.get() else "studio"))):
            strip.columnconfigure(i,weight=1,uniform="tiles")
            card=tk.Canvas(strip,height=1,width=1,bd=0,bg=PANEL,highlightthickness=0,
                           cursor="hand2",takefocus=1)
            card.grid(row=0,column=i,sticky="nsew",padx=(0 if i==0 else 5,0 if i==3 else 5))
            self.cards[label]=(card,ROOT/"docs"/(filename+".png"))
            for event in ("<Button-1>","<Return>","<space>"):
                card.bind(event,lambda e,l=label:self.example(l))
            card.bind("<Configure>",lambda e,l=label:self.paint_card(l))
            for event in ("<Enter>","<FocusIn>","<Leave>","<FocusOut>"):
                card.bind(event,lambda e,l=label,on=event in ("<Enter>","<FocusIn>"):self.paint_card(l,on))

        tk.Frame(root,bg=EDGE,height=1).pack(fill="x")
        bottom=tk.Frame(root,bg=BG,height=50)
        bottom.pack(fill="x",padx=22)
        bottom.pack_propagate(False)
        self.dot=self.label(bottom,"●",12,MINT)
        self.dot.pack(side="left",padx=(0,9))
        self.info=tk.Label(bottom,bg=BG,fg=MUTED,textvariable=self.state,anchor="w",
                           font=font(13),justify="left",wraplength=750)
        self.info.pack(side="left",fill="x",expand=True)
        self.progress=ttk.Progressbar(bottom,length=139,mode="indeterminate")
        self.path=self.cards[self.cover][1]
        for var in [self.vertical,self.duration,self.ai,self.quality,self.base,self.tool]:
            var.trace_add("write",self.changed)
        self.switch("idle")
        self.changed()
        root.bind("<Configure>",self.layout,add="+")
        root.protocol("WM_DELETE_WINDOW",self.close)

    def layout(self,event):
        if event.widget!=self.root:
            return
        compact=event.height<700
        if compact!=self.small:
            self.small=compact
            self.strip.config(height=99 if compact else 124)
            self.left.grid_rowconfigure(1,minsize=79 if compact else 110)

    def label(self,parent,text,size=14,color=MUTED,bold=False):
        return tk.Label(parent,text=text,fg=color,bg=parent["bg"],justify="left",
                        font=font(size,bold),anchor="w",bd=0,padx=0,pady=0)

    def options(self,parent,var,choices):
        strip=tk.Frame(parent,bg=parent["bg"])
        for i,(title,val,symbol) in enumerate(choices):
            strip.columnconfigure(i,weight=1,uniform="segments")
            btn=Button(strip,title,lambda value=val:var.set(value),36,38,"option",symbol)
            btn.grid(row=0,column=i,sticky="ew",padx=(0 if i==0 else 3,0 if i==len(choices)-1 else 3))
            self.buttons.append((btn,var,val))
        self.sync()
        return strip

    def sync(self):
        for button,var,value in self.buttons:
            if button.winfo_exists():
                button.flag("selected",var.get()==value)

    def paint_card(self,label,hover=False):
        c,path=self.cards[label]
        w,h=c.winfo_width(),c.winfo_height()
        if w<10 or h<10:
            return
        selected=label==self.cover
        c.delete("all")
        if getattr(c,"dims",None)!=(w,h):
            c.photo=photo(path,w-4,h-32)
            c.dims=(w,h)
        c.create_image(w/2,(h-30)/2+1,image=c.photo)
        c.create_text(w/2,h-16,text=label,font=font(13,selected),fill=MINT if selected else WHITE)
        edge=MINT if selected else ("#8297a8" if hover else EDGE)
        c.create_rectangle(1,1,w-1,h-1,outline=edge,width=2 if selected else 1)
        if selected:
            c.create_oval(w-28,7,w-8,27,fill=MINT,outline="")
            icon(c,"check",w-18,17,INK)

    def cancel_fit(self,*args):
        if self.photo_job:
            self.root.after_cancel(self.photo_job)
            self.photo_job=None

    def request_fit(self,*args):
        self.cancel_fit()
        self.photo_job=self.root.after(65,self.fit)

    def fit(self):
        self.photo_job=None
        w,h=self.stage.winfo_width()-2,self.stage.winfo_height()-2
        if min(w,h)>10 and self.path and self.path.is_file():
            self.image=photo(self.path,w,h)
            self.picture.config(image=self.image)

    def show(self,path):
        self.path=path
        self.request_fit()

    def expand(self):
        if not self.path or not self.path.is_file():
            return
        win=tk.Toplevel(self.root,bg=BG)
        win.title(self.caption["text"]+"  ·  "+self.badge["text"])
        w,h=self.root.winfo_screenwidth()-90,self.root.winfo_screenheight()-120
        win.photo=photo(self.path,min(w,1440),min(h,920))
        picture=tk.Label(win,bg=BG,image=win.photo,cursor="hand2")
        picture.pack()
        picture.bind("<Button-1>",lambda e:win.destroy())
        win.bind("<Escape>",lambda e:win.destroy())

    def example(self,label):
        if self.worker:
            self.state.set("当前任务完成后即可切换场景。")
            return
        self.cover=label
        self.desc.delete("1.0","end")
        self.desc.insert("end","几何圆环产品转台展示" if label=="产品展示" and not self.ai.get() else SUGGEST[label])
        self.desc.edit_modified(False)
        self.approved=None
        self.caption.config(text=label)
        self.show(self.cards[label][1])
        for name in self.cards:
            self.paint_card(name)
        self.switch("idle")
        self.changed()
        self.state.set("已填入示例描述，可以直接预览，也可以改成自己的想法。")

    def clear(self):
        if self.worker:
            return
        self.desc.delete("1.0","end")
        self.desc.focus_set()

    def edited(self,event):
        if self.desc.edit_modified():
            self.desc.edit_modified(False)
            self.changed()

    def changed(self,*args):
        self.sync()
        self.hint.config(text="开启后会发送描述和预览图，使用 Codex 额度。\n森林素材首次使用时需要联网下载。" if self.ai.get()
                         else "本地匹配场景，不使用 Codex 额度。\n森林素材首次使用时需要联网下载。")
        if self.old_ai!=self.ai.get():
            self.old_ai=self.ai.get()
            label="产品展示"
            c,_=self.cards[label]
            c.dims=None
            self.cards[label]=(c,ROOT/"docs"/("vase.png" if self.old_ai else "studio.png"))
            self.paint_card(label)
            if self.cover==label and not self.worker:
                self.example(label)
                return
        if self.worker:
            return
        if self.mode in ("ready","done") and self.approved and self.approved!=self.brief():
            self.switch("dirty")
            self.state.set("设置已更改。请重新预览，确认新画面后再生成。")
        if self.mode in ("idle","dirty"):
            self.subtitle.config(text=("手机竖屏  ·  9:16" if self.vertical.get() else "电脑横屏  ·  16:9")+
                                 f"     /     {self.duration.get()} 秒")
            if self.cover:
                example=SUGGEST[self.cover]
                if self.desc.get("1.0","end").strip() not in (example,"几何圆环产品转台展示"):
                    self.cover=None
                    for name in self.cards:
                        self.paint_card(name)

    def switch(self,mode):
        self.mode=mode
        self.badge.config(text={"idle":"示例画面","dirty":"上次预览","preview":"正在预览",
                                "final":"正在生成","ready":"预览完成","done":"成片已保存",
                                "error":"任务已停止"}[mode])
        for btn in [self.preview,self.finish,self.retry,self.watch,self.stop]:
            btn.pack_forget()
        self.finish.active(mode=="ready")
        self.desc.configure(state="disabled" if self.worker else "normal")
        self.preview.active(mode not in ("preview","final"))
        self.progress.stop()
        self.progress.pack_forget()
        if mode in ("idle","dirty","error","preview"):
            for widget in self.frames.winfo_children():
                widget.destroy()
            self.context.pack(side="right")
        if mode in ("preview","final"):
            self.stop.pack(fill="x")
            self.progress.config(mode="indeterminate")
            self.progress.pack(side="right")
            self.progress.start(15)
        elif mode in ("ready","done"):
            self.retry.pack(side="left",padx=(0,6))
            (self.finish if mode=="ready" else self.watch).pack(side="left",fill="x",expand=True)
        else:
            self.preview.pack(fill="x")
        self.dot.config(fg="#ffad87" if mode=="error" else MINT)

    def play(self):
        if self.output and self.output.is_file():
            self.open_path(self.output)
        else:
            self.folder()

    def advanced(self):
        subprocess.Popen([sys.executable,str(ROOT/"studio.py")],cwd=ROOT)

    def settings(self):
        window=tk.Toplevel(self.root,bg=PANEL)
        window.title("创作设置")
        window.transient(self.root)
        window.grab_set()
        for key,var,fn in [("Blender 程序",self.tool,filedialog.askopenfilename),
                           ("视频保存位置",self.base,filedialog.askdirectory)]:
            row=tk.Frame(window,bg=PANEL)
            row.pack(fill="x",padx=22,pady=(18,0))
            self.label(row,key,14,WHITE,True).pack(anchor="w",pady=(0,7))
            tk.Entry(row,textvariable=var,width=48,bg=BOX,fg=WHITE,insertbackground=MINT,bd=0,
                     font=font(14)).pack(side="left",fill="x",expand=True,ipady=7,padx=(0,8))
            Button(row,"浏览",lambda v=var,f=fn:v.set(f(parent=window) or v.get()),70,34).pack(side="right")
        self.label(window,"画面清晰度",14,WHITE,True).pack(anchor="w",padx=22,pady=(22,8))
        self.buttons=[item for item in self.buttons if item[0].winfo_exists()]
        self.options(window,self.quality,[("快速试拍","draft",""),("标准 · 推荐","normal",""),
                                         ("高清 · 较慢","high","")]).pack(fill="x",padx=22)
        Button(window,"完成",window.destroy,108,38,"primary").pack(anchor="e",padx=22,pady=22)
        window.bind("<Escape>",lambda e:window.destroy())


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
        self.caption.config(text="森林骑行")
        self.show(job/"preview0.png" if (job/"preview0.png").is_file() else self.cards["林间骑行"][1])
        self.subtitle.config(text="继续上次的骑行任务")
        for widget in self.frames.winfo_children():
            widget.destroy()
        self.context.pack_forget()
        self.start("final")

    def start(self,action):
        self.stopped=False
        self.action = action
        self.state.set("准备中…")
        self.status_file = self.job/"status.json"
        write(self.status_file,{"message":"准备中…"})
        with (self.job/"worker.log").open("ab") as log:
            self.worker = subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"movie.py"),
                               str(self.job),self.tool.get(),action],cwd=ROOT,stdout=log,
                               stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.switch(action)
        self.root.after(400,self.poll)

    def poll(self):
        try:
            msg = json.loads(self.status_file.read_bytes())["message"]
            if self.action=="final" and (self.job/"frames").is_dir():
                cfg = json.loads((self.job/"config.json").read_bytes())
                count = len(list((self.job/"frames").glob("frame*.png")))
                self.progress.stop()
                self.progress.config(mode="determinate",maximum=cfg["seconds"]*cfg["fps"],value=count)
                msg += f"  ·  {count} / {cfg['seconds']*cfg['fps']}"
            self.state.set(msg)
        except (OSError,ValueError):
            pass
        if self.worker.poll() is None:
            self.root.after(500,self.poll)
            return
        code = self.worker.returncode
        self.worker = None
        if code:
            self.switch("error")
            self.state.set("已停止当前任务。" if self.stopped else "生成失败。"+self.state.get()[:72]+"  请查看任务文件夹。")
            return
        if self.action=="preview":
            self.approved = json.loads((self.job/"brief.json").read_bytes())
            cfg = json.loads((self.job/"config.json").read_bytes())
            self.caption.config(text=SCENES[cfg["scene"]])
            self.subtitle.config(text=("手机竖屏" if cfg["height"]>cfg["width"] else "电脑横屏")+
                                 f"   ·   {cfg['seconds']} 秒")
            self.context.pack_forget()
            self.switch("ready")
            self.state.set("预览完成。可以放大检查画面，满意后点「生成视频」。")
            self.shots=[]
            if cfg["scene"]=="ride":
                for i,label in enumerate(["开头","途中","结尾"]):
                    b=Button(self.frames,label,lambda j=i:self.select_shot(j),62,32,"option",size=13)
                    b.pack(side="left",padx=2)
                    self.shots.append(b)
            self.select_shot(0)
        else:
            self.output=next((f for f in self.job.glob("*.mp4") if f.name!="encoding.mp4"),None)
            self.switch("done")
            self.state.set("视频已保存。点击「播放成片」查看，或从右上角打开文件夹。")
        self.changed()

    def select_shot(self,index):
        self.show(self.job/f"preview{index}.png")
        for i,button in enumerate(self.shots):
            button.flag("selected",i==index)

    def folder(self):
        folder = self.job or Path(self.base.get()).resolve()
        folder.mkdir(exist_ok=True,parents=True)
        self.open_path(folder)

    def open_path(self,folder):
        if os.name=="nt":
            os.startfile(str(folder))
        else:
            subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open",str(folder)])

    def cancel(self):
        if self.worker and self.worker.poll() is None:
            self.stopped=True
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
