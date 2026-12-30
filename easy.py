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
from controls import native_dpi,px
from movie import write
from studio import locate
from workspace import Workspace, PROJECTS, duration_label

ROOT = Path(__file__).resolve().parent
SUGGEST = {
    "林间骑行":"第一人称骑山地车穿过清晨的薄雾森林，快速下坡，能看见车把。",
    "汽车环绕":"环绕拍摄一辆青色跑车，展台灯光柔和。",
    "建筑漫游":"夕阳下，沿着水边拱廊慢慢推进。",
    "产品展示":"暖色陶瓷花瓶产品转台展示。"
}


class Easy(Workspace):
    def __init__(self,root):
        self.root = root
        root.title("OrbitForge 3.7    ·    轻松创作")
        root.configure(bg=BG)
        root.minsize(px(910),px(650))
        root.geometry(f"{min(px(1460),root.winfo_screenwidth()-36)}x{min(px(860),root.winfo_screenheight()-94)}")
        root.option_add("*Font",("Microsoft YaHei UI",10))
        self.worker = self.job = self.approved = None
        self.state = tk.StringVar(value="输入想法后，点「Codex 优化」获取可编辑的描述。也可以直接用原文预览。")
        self.use_draft=False
        self.rewrite_dir=None
        self.tool = tk.StringVar(value=locate())
        self.base = tk.StringVar(value=str(PROJECTS))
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
        self.init_workspace()

        top = tk.Frame(root,bg=BG,height=px(53))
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
        Button(top,"新建",self.new_project,64,33,"ghost",size=13).pack(side="left",padx=5)
        Button(top,"保存",self.save_project,64,33,"ghost",size=13).pack(side="left")
        Button(top,"撤销",self.undo,64,33,"ghost",size=13).pack(side="left")
        for title,cmd,name,width in [
                ("设置",self.settings,"settings",75),("高级",self.advanced,"tune",76),
                ("任务队列",self.queue_panel,"resume",105),("我的项目",self.collection,"folder",107),
                ("素材库",lambda:self.collection(True),"folder",95)]:
            Button(top,title,cmd,width,36,"ghost",name,13).pack(side="right",padx=2)
        tk.Frame(root,height=1,bg=EDGE).pack(fill="x")
        body=self.body=tk.Frame(root,bg=BG)
        body.pack(fill="both",expand=True,padx=14,pady=(10,6))
        body.grid_columnconfigure(0,weight=0,minsize=px(330))
        body.grid_columnconfigure(1,weight=1)
        body.grid_rowconfigure(0,weight=1)
        self.left=left=tk.Frame(body,bg=PANEL,highlightthickness=1,highlightbackground=EDGE)
        left.grid(row=0,column=0,sticky="nsew")
        left.grid_propagate(False)
        left.columnconfigure(0,weight=1)
        left.rowconfigure(1,weight=2,minsize=62)
        left.rowconfigure(3,weight=3,minsize=76)
        def field(widget,row,top=0,bottom=0):
            widget.grid(row=row,column=0,sticky="nsew",padx=18,pady=(top,bottom))

        row=tk.Frame(left,bg=PANEL)
        field(row,0,10,6)
        self.label(row,"你的描述",16,WHITE,True).pack(side="left")
        self.optimize=Button(row,"Codex 优化",self.rewrite,114,32,"normal","arrow",13)
        self.optimize.pack(side="right")
        Button(row,"清空",self.clear,54,28,"ghost",size=13).pack(side="right",padx=4)
        self.border=tk.Frame(left,bg=EDGE)
        field(self.border,1)
        self.desc=tk.Text(self.border,wrap="char",height=1,width=12,relief="flat",bg=BG,bd=0,
                          font=font(15),fg=WHITE,insertbackground=MINT,padx=10,pady=6,
                          selectbackground="#265e54",spacing2=3,spacing3=3,undo=True)
        self.desc.pack(fill="both",expand=True,padx=1,pady=1)
        self.desc.insert("1.0",SUGGEST[self.cover])
        self.desc.edit_modified(False)
        self.desc.bind("<<Modified>>",self.edited)
        self.desc.bind("<FocusIn>",lambda e:self.border.config(bg=MINT))
        self.desc.bind("<FocusOut>",lambda e:self.border.config(bg=EDGE))
        row=tk.Frame(left,bg=PANEL)
        field(row,2,7,4)
        self.label(row,"优化描述",16,WHITE,True).pack(side="left")
        self.source_label=self.label(row,"",12,MINT)
        self.source_label.pack(side="left",padx=10)
        self.swap=Button(row,"改用原文",self.swap_source,84,28,"ghost",size=13)
        self.swap.pack(side="right")
        self.draft_border=tk.Frame(left,bg=EDGE)
        field(self.draft_border,3)
        self.draft=tk.Text(self.draft_border,wrap="char",height=1,width=12,relief="flat",bg=BG,bd=0,
                           font=font(15),fg=WHITE,insertbackground=MINT,padx=10,pady=6,
                           selectbackground="#265e54",spacing2=3,spacing3=3,undo=True)
        self.draft.pack(fill="both",expand=True,padx=1,pady=1)
        for box in (self.desc,self.draft):
            self.scroll_text(box)
        self.placeholder=self.label(self.draft,"优化稿会显示在这里，可直接修改。",13)
        self.placeholder.config(bg=BG,cursor="xterm")
        self.placeholder.bind("<Button-1>",lambda e:self.draft.focus_set())
        self.draft.bind("<<Modified>>",self.edited)
        self.draft.bind("<FocusIn>",lambda e:self.placeholder.place_forget())
        self.draft.bind("<FocusOut>",lambda e:self.sync_source())
        field(self.label(left,"画面方向",14,WHITE,True),4,10,4)
        field(self.options(left,self.vertical,[("电脑横屏",False,"monitor"),("手机竖屏",True,"phone")]),5)
        field(self.label(left,"视频时长",14,WHITE,True),6,9,4)
        times=tk.Frame(left,bg=PANEL)
        field(times,7)
        quick=self.options(times,self.duration,[("6 秒",6,""),("12 秒",12,""),("30 秒",30,"")])
        quick.pack(side="left",fill="x",expand=True)
        self.length_btn=Button(times,"长视频 / 自定义",self.duration_picker,124,38,"option",size=13)
        self.length_btn.pack(side="right",padx=(6,0))
        row=tk.Frame(left,bg=PANEL)
        field(row,8,9)
        self.label(row,"Codex 智能选景",15,WHITE,True).pack(side="left")
        Toggle(row,self.ai).pack(side="right")
        self.hint=self.label(left,"",12,MUTED)
        self.hint.config(wraplength=px(315))
        field(self.hint,9,2,1)
        self.actions=tk.Frame(left,bg=PANEL)
        field(self.actions,10,9,12)
        self.preview=Button(self.actions,"打开实时预览",self.try_shot,150,46,"primary","arrow",16)
        self.finish=Button(self.actions,"生成视频",self.render,148,46,"primary","play",16)
        self.stop=Button(self.actions,"停止任务",self.cancel,120,46,"normal","stop")
        self.watch=Button(self.actions,"播放成片",self.play,120,46,"primary","play",16)
        self.retry=Button(self.actions,"返回选景",self.back,114,46,"normal")
        self.right=right=tk.Frame(body,bg=BG)
        right.grid(row=0,column=1,sticky="nsew",padx=(14,0))
        right.grid_columnconfigure(0,weight=1)
        right.grid_rowconfigure(1,weight=1)
        top=tk.Frame(right,bg=BG)
        top.grid(row=0,column=0,sticky="ew",pady=(0,9))
        self.caption=self.label(top,"林间骑行",18,WHITE,True)
        self.caption.pack(side="left")
        self.badge=self.label(top,"示例画面",12,MINT)
        self.badge.config(padx=9,pady=3,bg="#193630")
        self.badge.pack(side="left",padx=12)
        Button(top,"放大",self.expand,69,32,"ghost","expand",13).pack(side="right")
        self.proof_btn=Button(top,"成片单帧",self.proof,87,32,"normal",size=13)
        self.proof_btn.pack(side="right",padx=4)
        self.proof_btn.bind("<Button-3>",self.proof_quality)
        self.hd_btn=Button(top,"自动高清",self.quality_mode,88,32,"normal",size=13)
        self.hd_btn.pack(side="right")
        self.stage=tk.Frame(right,bg="#080b0e",highlightthickness=1,highlightbackground=EDGE)
        self.stage.grid(row=1,column=0,sticky="nsew")
        self.picture=tk.Label(self.stage,bg="#080b0e",cursor="hand2",bd=0)
        self.picture.place(x=0,y=0,relwidth=1,relheight=1)
        self.picture.bind("<Button-1>",lambda e:self.expand())
        self.stage.bind("<Configure>",self.request_fit)
        self.stage.bind("<Destroy>",self.cancel_fit)
        details=tk.Frame(right,bg=BG,height=px(27))
        details.grid(row=2,column=0,sticky="ew",pady=(5,2))
        details.pack_propagate(False)
        self.subtitle=self.label(details,"",13)
        self.subtitle.pack(side="left")
        self.context=self.label(details,"点击下方场景可替换描述",12)
        self.context.pack(side="right")
        self.dock=tk.Frame(body,bg=BG)
        self.dock.grid(row=1,column=0,columnspan=3,sticky="ew",pady=(8,0))
        self.dock.columnconfigure(0,weight=1)
        self.strip=strip=tk.Frame(self.dock,bg=BG,height=px(106))
        strip.grid(row=1,column=0,sticky="ew")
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
        bottom=tk.Frame(root,bg=BG,height=px(47))
        bottom.pack(fill="x",padx=22)
        bottom.pack_propagate(False)
        self.dot=self.label(bottom,"●",12,MINT)
        self.dot.pack(side="left",padx=(0,9))
        self.export=Button(bottom,"生成视频",self.render,148,38,"primary","play",15)
        self.export.pack(side="right")
        self.info=tk.Label(bottom,bg=BG,fg=MUTED,textvariable=self.state,anchor="w",
                           font=font(13),justify="left",wraplength=px(660))
        self.info.pack(side="left",fill="x",expand=True)
        self.progress=ttk.Progressbar(bottom,length=139,mode="indeterminate")
        self.path=self.cards[self.cover][1]
        self.make_editor()
        self.build_workbench(bottom)
        for var in [self.vertical,self.duration,self.ai,self.base,self.tool]:
            var.trace_add("write",self.changed)
        self.switch("idle")
        self.changed()
        root.bind("<Configure>",self.layout,add="+")
        root.protocol("WM_DELETE_WINDOW",self.close)

    def layout(self,event):
        if event.widget!=self.root:
            return
        compact=event.height<px(770)
        if compact!=self.small:
            self.small=compact
            self.strip.config(height=px(90 if compact else 112))
            self.left.grid_rowconfigure(1,minsize=px(62 if compact else 78))
        self.arrange(event.width,compact)

    def label(self,parent,text,size=14,color=MUTED,bold=False):
        return tk.Label(parent,text=text,fg=color,bg=parent["bg"],justify="left",
                        font=font(size,bold),anchor="w",bd=0,padx=0,pady=0)

    def scroll_text(self,box):
        bar=ttk.Scrollbar(box.master,command=box.yview)
        def update(first,last):
            if float(first)<=0 and float(last)>=1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right",fill="y",before=box,pady=1,padx=(0,1))
            bar.set(first,last)
        box.configure(yscrollcommand=update)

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
            c.photo=photo(path,w-4,h-px(32))
            c.dims=(w,h)
        c.create_image(w/2,(h-px(30))/2+1,image=c.photo)
        c.create_text(w/2,h-px(16),text=label,font=font(13,selected),fill=MINT if selected else WHITE)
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
        if self.live:
            self.draw_live()
            return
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
        if self.live:
            from PIL import ImageTk,Image
            if self.playing:
                self.toggle()
            frame=self.live.draw(self.idx,self.xform,fine=True)
            frame.thumbnail((w,h),Image.Resampling.LANCZOS)
            win.photo=ImageTk.PhotoImage(frame)
        else:
            win.photo=photo(self.path,min(w,1920),min(h,1080))
        picture=tk.Label(win,bg=BG,image=win.photo,cursor="hand2")
        picture.pack()
        picture.bind("<Button-1>",lambda e:win.destroy())
        win.bind("<Escape>",lambda e:win.destroy())

    def back(self):
        self.leave_live()
        self.approved=None
        self.caption.config(text="场景示例")
        self.show(self.cards[self.cover or "林间骑行"][1])
        self.switch("idle")
        self.changed()
        self.state.set("上次构图已存入「我的项目」，下次可以接着调整。")

    def example(self,label):
        if self.worker:
            self.state.set("当前任务完成后即可切换场景。")
            return
        self.leave_live()
        self.cover=label
        self.set_texts("几何圆环产品转台展示" if label=="产品展示" and not self.ai.get() else SUGGEST[label])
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
        self.set_texts("")
        self.changed()
        self.desc.focus_set()

    def set_texts(self,original,draft="",use_draft=False):
        for box,text in ((self.desc,original),(self.draft,draft)):
            box.config(state="normal")
            box.delete("1.0","end")
            box.insert("1.0",text)
            box.edit_reset()
            box.edit_modified(False)
        self.use_draft=bool(use_draft and draft.strip())
        self.sync_source()

    def sync_source(self):
        available=bool(self.draft.get("1.0","end-1c").strip())
        active=available and self.use_draft
        self.source_label.config(text="预览使用此稿" if active else "预览使用原文",fg=MINT if active else MUTED)
        self.draft_border.config(bg=MINT if active else EDGE)
        self.swap.title="改用原文" if active else "采用此稿"
        self.swap.active(available and not self.worker)
        self.optimize.active(not self.worker and bool(self.desc.get("1.0","end-1c").strip()))
        if self.draft.get("1.0","end-1c") or self.root.focus_get()==self.draft:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=11,y=10)

    def swap_source(self):
        if self.worker:
            return
        self.use_draft=not self.use_draft
        self.changed()

    def edited(self,event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.use_draft=event.widget==self.draft and bool(self.draft.get("1.0","end-1c").strip())
            self.changed()

    def rewrite(self):
        original=self.desc.get("1.0","end-1c").strip()
        if self.worker or not original:
            return
        if not shutil.which("codex"):
            self.state.set("未找到 Codex CLI。请安装并登录后重试，或直接编辑下方描述。")
            return
        try:
            self.rewrite_dir=tempfile.TemporaryDirectory(prefix="OrbitForge-text-")
            folder=Path(self.rewrite_dir.name)
            write(folder/"brief.json",{"text":original})
            self.return_mode=self.mode
            self.start("rewrite",folder)
        except OSError as e:
            self.cleanup_rewrite()
            self.state.set("无法启动 Codex 优化。"+str(e)[:100])

    def cleanup_rewrite(self):
        if self.rewrite_dir:
            self.rewrite_dir.cleanup()
            self.rewrite_dir=None

    def finish_rewrite(self,code):
        self.switch(self.return_mode)
        if self.live:
            self.badge.config(text="实时预览")
        try:
            if code or self.stopped:
                self.state.set("已停止优化，原文和已有稿件保留。" if self.stopped else
                               "优化失败，已保留原文和已有稿件。"+self.state.get()[:75])
                return
            text=json.loads((self.status_file.parent/"rewrite.json").read_bytes())["text"]
            self.draft.edit_separator()
            self.draft.replace("1.0","end-1c",text)
            self.draft.edit_separator()
            self.draft.edit_modified(False)
            self.use_draft=True
            self.draft.focus_set()
            self.draft.see("1.0")
            self.state.set("优化稿已填入下方，可直接修改。确认后点「打开实时预览」。")
        except (OSError,ValueError,KeyError):
            self.state.set("读取优化稿失败，请重试。")
        finally:
            self.cleanup_rewrite()
            self.changed()

    def changed(self,*args):
        n=self.duration.get()
        custom=n not in (6,12,30)
        value=duration_label(n) if n%60==0 or n<60 else f"{n//3600:02}:{n//60%60:02}:{n%60:02}"
        self.length_btn.title=value+"  ▾" if custom else "长视频 / 自定义"
        self.length_btn.flag("selected",custom)
        if self.restore:
            return
        self.sync_source()
        self.sync()
        self.hint.config(text="优化和智能选景会发送对应描述并使用额度。" if self.ai.get()
                         else "选景在本地完成。点击优化仍会调用 Codex。")
        if self.old_ai!=self.ai.get():
            self.old_ai=self.ai.get()
            label="产品展示"
            c,_=self.cards[label]
            c.dims=None
            self.cards[label]=(c,ROOT/"docs"/("vase.png" if self.old_ai else "studio.png"))
            self.paint_card(label)
            if self.cover==label and not self.worker and not self.draft.get("1.0","end-1c").strip():
                self.example(label)
                return
        if self.worker:
            return
        if self.mode in ("ready","done") and self.approved and self.approved!=self.brief():
            self.leave_live()
            self.switch("dirty")
            self.state.set("设置已更改。请重新预览，确认新画面后再生成。")
        if self.mode in ("idle","dirty"):
            self.subtitle.config(text=("手机竖屏  ·  9:16" if self.vertical.get() else "电脑横屏  ·  16:9")+
                                 "     /     "+duration_label(self.duration.get()))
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
                                "rewrite":"正在优化描述","error":"任务已停止"}[mode])
        for btn in [self.preview,self.finish,self.retry,self.watch,self.stop]:
            btn.pack_forget()
        self.finish.active(mode=="ready")
        self.export.active(mode=="ready" and bool(self.live))
        self.proof_btn.active(mode=="ready" and bool(self.live))
        self.hd_btn.active(mode=="ready" and bool(self.live))
        self.desc.configure(state="disabled" if self.worker else "normal")
        self.draft.configure(state="disabled" if self.worker else "normal")
        self.sync_source()
        self.preview.active(mode not in ("preview","final"))
        self.progress.stop()
        self.progress.pack_forget()
        if mode in ("idle","dirty","error","preview"):
            self.context.pack(side="right")
        if mode in ("preview","final","rewrite"):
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
                           ("视频保存位置",self.output_dir,filedialog.askdirectory)]:
            row=tk.Frame(window,bg=PANEL)
            row.pack(fill="x",padx=22,pady=(18,0))
            self.label(row,key,14,WHITE,True).pack(anchor="w",pady=(0,7))
            tk.Entry(row,textvariable=var,width=48,bg=BOX,fg=WHITE,insertbackground=MINT,bd=0,
                     font=font(14)).pack(side="left",fill="x",expand=True,ipady=7,padx=(0,8))
            Button(row,"浏览",lambda v=var,f=fn:v.set(f(parent=window) or v.get()),70,34).pack(side="right")
        Button(window,"继续旧版骑行任务",self.resume,178,34).pack(anchor="w",padx=22,pady=(14,0))
        self.buttons=[item for item in self.buttons if item[0].winfo_exists()]
        Button(window,"完成",window.destroy,108,38,"primary").pack(anchor="e",padx=22,pady=22)
        window.bind("<Escape>",lambda e:window.destroy())


    def brief(self):
        original=self.desc.get("1.0","end-1c").strip()
        draft=self.draft.get("1.0","end-1c").strip()
        use=bool(self.use_draft and draft)
        return dict(text=draft if use else original,original=original,draft=draft,use_draft=use,codex=self.ai.get(),
                    seconds=self.duration.get(),vertical=self.vertical.get(),quality="normal")

    def ready(self):
        if self.worker or self.busy:
            return False
        if not Path(self.tool.get()).is_file():
            path = filedialog.askopenfilename(title="首次使用，请找到 Blender 的 blender.exe")
            if not path:
                return False
            self.tool.set(path)
        return True

    def try_shot(self,asset_id=None,asset_name=None):
        if not self.ready():
            return
        brief = self.brief()
        if asset_id:
            name="产品转台展示 "+(asset_name or asset_id)
            brief.update(text=name,original=name,draft="",use_draft=False,codex=False,asset_id=asset_id)
        elif self.selected_model and not brief["codex"] and brief["text"]==self.selected_model[1]:
            # Preserve the selected library model when only framing or timing changes.
            brief["asset_id"]=self.selected_model[0]
        if not brief["text"]:
            self.state.set("写一句想拍的画面，或者点击一个例子。")
            return
        try:
            self.leave_live()
            parent = Path(self.base.get()).resolve()
            parent.mkdir(exist_ok=True,parents=True)
            self.job = Path(tempfile.mkdtemp(prefix="Movie-",dir=parent))
            self.pending_job=self.job
            write(self.job/"brief.json",brief)
            self.approved = None
            self.start("layout")
        except OSError as e:
            self.state.set(str(e))

    def render(self):
        if self.approved!=self.brief():
            self.state.set("描述或设置已改变，请再点一次「打开实时预览」。")
        elif self.ready():
            self.quality_picker()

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
        self.leave_live()
        self.job = job
        self.approved = None
        self.caption.config(text="森林骑行")
        self.show(job/"preview0.png" if (job/"preview0.png").is_file() else self.cards["林间骑行"][1])
        self.subtitle.config(text="继续上次的骑行任务")
        self.context.pack_forget()
        self.start("final")

    def start(self,action,folder=None):
        folder=folder or self.job
        self.stopped=False
        self.action = action
        self.state.set("准备中…")
        self.status_file = folder/"status.json"
        write(self.status_file,{"message":"准备中…"})
        with (folder/"worker.log").open("ab") as log:
            self.worker = subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"movie.py"),
                               str(folder),self.tool.get(),action],cwd=ROOT,stdout=log,
                               stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.switch("preview" if action=="layout" else action)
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
        if self.action=="rewrite":
            self.finish_rewrite(code)
            return
        if code:
            self.switch("error")
            self.state.set("已停止当前任务。" if self.stopped else "生成失败。"+self.state.get()[:72]+"  请查看任务文件夹。")
            if not self.stopped and self.action=="layout" and any(x in self.state.get() for x in ("未匹配","下载","模型没有","不存在","素材库中","glTF")):
                self.missing_asset()
            return
        if self.action=="layout":
            self.open_project(self.job)
            return
        self.output=next((f for f in self.job.glob("*.mp4") if f.name!="encoding.mp4"),None)
        self.switch("done")
        self.state.set("视频已保存。点击「播放成片」查看。")
        self.changed()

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
        if self.busy:
            self.state.set("请等待本次编辑操作完成后再关闭。")
            return
        if (self.worker or (self.browser and self.browser.worker)) and not messagebox.askyesno("退出","停止本次生成并关闭工作台？"):
            return
        if self.browser and self.browser.worker:
            self.browser.stop()
            self.browser.worker.wait()
            self.browser.cleanup()
        self.leave_live()
        self.cancel()
        if self.rewrite_dir and self.worker:
            self.worker.wait()
            self.cleanup_rewrite()
        self.root.destroy()


if __name__=="__main__":
    native_dpi()
    app = tk.Tk()
    Easy(app)
    app.mainloop()
