"""One window for model creation, lookup and reversible library edits."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox,simpledialog

import library
from controls import Button, BG, PANEL, MINT, WHITE, MUTED, EDGE, font, photo, px
from movie import write

ROOT=Path(__file__).resolve().parent


class AssetBrowser:
    def __init__(self,app):
        self.app=app
        self.worker=self.temp=None
        self.deleted=False
        self.win=win=app.window("素材库",886,564)
        win.protocol("WM_DELETE_WINDOW",win.withdraw)
        win.bind("<Escape>",lambda e:win.withdraw())
        def row(pady):
            bar=tk.Frame(win,bg=PANEL)
            bar.pack(fill="x",padx=18,pady=pady)
            return bar

        def entry(parent,var):
            return tk.Entry(parent,textvariable=var,bg=BG,fg=WHITE,font=font(14),bd=0,
                            insertbackground=MINT,highlightthickness=1,highlightcolor=MINT,
                            highlightbackground=EDGE,selectbackground="#285545")

        header=row((16,9))
        app.label(header,"生成模型",18,WHITE,True).pack(side="left")
        app.label(header,"描述一个静态物品，完成后自动入库。会使用 Codex 额度。",13).pack(side="left",padx=14)
        top=row(0)
        self.text=tk.StringVar()
        self.generate=Button(top,"Codex 生成",self.start,142,40,"primary","arrow")
        self.generate.pack(side="right",padx=(10,0))
        self.prompt=entry(top,self.text)
        self.prompt.pack(side="left",fill="x",expand=True,ipady=px(9))
        self.prompt.bind("<Return>",lambda e:self.start() if not self.worker else None)
        self.status=app.label(win,"适合家具、道具和摆件。保存为 GLB 和可编辑的 Blender 工程。",13)
        self.status.pack(anchor="w",padx=18,pady=(7,11))
        tk.Frame(win,bg=EDGE,height=1).pack(fill="x",padx=18)
        search=row((11,0))
        self.query=tk.StringVar()
        self.heading=app.label(search,"我的素材",16,WHITE,True)
        self.heading.pack(side="left")
        self.bin=Button(search,"回收站",self.toggle_bin,92,34,"normal",size=13)
        self.bin.pack(side="right")
        app.label(search,"搜索",13).pack(side="left",padx=(20,6))
        self.search=entry(search,self.query)
        self.search.pack(side="left",expand=True,fill="x",ipady=px(6))
        Button(search,"清空",lambda:self.query.set(""),52,32,"ghost",size=13).pack(side="left",padx=6)
        self.query.trace_add("write",lambda *_:self.filter())
        win.bind("<Control-f>",lambda e:self.search.focus_set())

        bottom=row((0,15))
        self.use=Button(bottom,"使用模型",self.apply,132,38,"primary","play")
        self.use.pack(side="right")
        self.remove=Button(bottom,"删除",self.move,80,38)
        self.remove.pack(side="left")
        self.rename=Button(bottom,"改名",self.change_name,80,38)
        self.rename.pack(side="left",padx=8)
        self.open=Button(bottom,"打开文件夹",self.open_folder,120,38,"normal","folder",13)
        self.open.pack(side="left")
        Button(bottom,"导入",app.import_asset,72,38).pack(side="left",padx=5)
        Button(bottom,"收藏",lambda:app.star_asset(self.current()),72,38).pack(side="left")
        Button(bottom,"三维查看",lambda:app.spin_asset(self.current()),94,38).pack(side="left",padx=5)
        self.total=app.label(bottom,"",13)
        self.total.pack(side="left",padx=15)
        bottom.pack_configure(side="bottom")

        body=tk.Frame(win,bg=PANEL)
        body.pack(fill="both",expand=True)
        side=tk.Frame(body,bg=BG,width=px(245))
        side.pack(side="right",fill="y",padx=(0,18),pady=12)
        side.pack_propagate(False)
        self.note=app.label(side,"",13)
        self.note.config(wraplength=px(223),justify="center",anchor="center")
        self.note.pack(side="bottom",fill="x",pady=(0,10),padx=6)
        self.picture=tk.Label(side,bg=BG,fg=MUTED,font=font(13),bd=0)
        self.picture.pack(expand=True,fill="both",padx=5,pady=6)
        self.table=app.table(body,[("素材名称",250),("类型",85),("来源",108),("大小",95)])
        self.table.bind("<<TreeviewSelect>>",lambda e:self.selected())
        self.table.bind("<Double-1>",lambda e:self.apply() if self.table.identify_row(e.y) else None)
        self.table.bind("<Return>",lambda e:self.apply())
        self.table.bind("<Delete>",lambda e:self.move() if not self.deleted else None)
        self.reload()

    def show(self):
        self.win.deiconify()
        self.win.lift()
        current=self.current()
        self.reload(current.folder if current else None)
        self.prompt.focus_set()

    def reload(self,select=None):
        self.all=library.items(self.deleted)
        self.all.sort(key=lambda a:(a.source!="Codex",a.name.casefold()))
        self.filter(select)
        if hasattr(self.app,"shelf") and self.app.shelf.mode!="选场景":
            self.app.shelf.refresh()

    def filter(self,select=None):
        tv=self.table
        tv.delete(*tv.get_children())
        self.visible={}
        pick=None
        for a in self.all:
            if a.matches(self.query.get()):
                size=f"{a.size/1048576:.1f} MB" if a.size>=102400 else f"{max(1,a.size//1024)} KB"
                iid=tv.insert("","end",values=(a.name,a.kind,a.source,size))
                self.visible[iid]=a
                if a.folder==select or pick is None:
                    pick=iid
        self.total.config(text=f"{len(self.visible)} 项")
        if pick:
            tv.selection_set(pick)
            tv.see(pick)
        self.selected()

    def current(self):
        sel=self.table.selection()
        return self.visible.get(sel[0]) if sel else None

    def selected(self):
        a=self.current()
        self.use.title="使用素材" if self.app.live else "使用模型"
        self.use.active(bool(a and (a.kind=="模型" or self.app.live) and not self.deleted))
        self.rename.active(bool(a and not self.deleted))
        self.remove.active(bool(a))
        self.open.active(bool(a))
        self.picture.config(image="",text="")
        self.picture.photo=None
        if not a:
            self.picture.config(text="未找到素材" if self.query.get() else "暂无素材")
            self.note.config(text="")
            return
        text=a.description
        if a.source=="Poly Haven" and a.kind=="模型" and a.image:
            text="材质预览 · "+text
        self.note.config(text=(text[:32]+("…" if len(text)>32 else ""))+f"\n已用于 {a.used} 个项目")
        if a.image:
            try:
                self.picture.photo=photo(a.image,px(218),px(192))
                self.picture.config(image=self.picture.photo)
                return
            except (OSError,ValueError,tk.TclError):
                pass
        self.picture.config(text=a.kind+"\n"+a.name[:18])

    def toggle_bin(self):
        self.deleted=not self.deleted
        self.heading.config(text="回收站" if self.deleted else "我的素材")
        self.bin.title="返回素材库" if self.deleted else "回收站"
        self.bin.paint()
        self.remove.title="恢复" if self.deleted else "删除"
        self.query.set("")
        self.reload()

    def change_name(self):
        a=self.current()
        if not a or self.deleted:
            return
        name=simpledialog.askstring("改名","素材名称",initialvalue=a.name,parent=self.win)
        if name is not None:
            try:
                library.rename(a,name)
                self.query.set("")
                self.reload(a.folder)
            except (OSError,ValueError) as e:
                messagebox.showerror("无法改名",str(e),parent=self.win)

    def move(self):
        a=self.current()
        if not a:
            return
        if self.app.worker:
            self.status.config(text="请等当前项目准备完成后再管理文件。")
            return
        if not self.deleted:
            detail=f"已有 {a.used} 个项目使用过它。" if a.used else ""
            if not messagebox.askyesno("删除素材",f"将「{a.name}」移到回收站？\n{detail}可在素材库中恢复。",
                                       parent=self.win,default="no"):
                return
        try:
            library.move_asset(a,self.deleted)
            self.reload()
            if not self.worker:
                self.status.config(text="已恢复到素材库。" if self.deleted else "已移入回收站，可以恢复。",fg=MINT)
        except (ValueError,OSError) as e:
            messagebox.showerror("操作失败",str(e),parent=self.win)

    def open_folder(self):
        a=self.current()
        if a:
            self.app.open_path(a.folder)

    def apply(self):
        a=self.current()
        if not a or self.deleted:
            return
        if a.kind!="模型" and not self.app.live:
            self.open_folder()
        elif self.app.worker:
            self.status.config(text="请等待当前项目准备完成。")
        elif self.app.live:
            self.win.withdraw()
            self.app.attach_asset(a)
        elif self.app.ready():
            self.win.withdraw()
            self.app.try_shot(a.folder.name,a.name)

    def start(self):
        if self.worker:
            self.stop()
            return
        text=self.text.get().strip()
        if not text or len(text)>1500:
            self.status.config(text="请先输入模型描述，最多 1500 字。",fg=MUTED)
            self.prompt.focus_set()
            return
        if self.app.worker:
            self.status.config(text="请等待当前项目准备完成。")
            return
        if not self.app.ready():
            return
        try:
            self.temp=tempfile.TemporaryDirectory(prefix=".creating-",dir=library.generated(),ignore_cleanup_errors=True)
            self.job=Path(self.temp.name)
            write(self.job/"brief.json",{"text":text})
            with (self.job/"worker.log").open("wb") as log:
                self.worker=subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"movie.py"),
                                      str(self.job),self.app.tool.get(),"model"],cwd=ROOT,
                                      stdout=log,stderr=subprocess.STDOUT,
                                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except OSError as e:
            self.status.config(text="启动失败。"+str(e)[:64],fg="#ffad87")
            self.cleanup()
            return
        self.stopped=False
        self.prompt.config(state="disabled")
        self.status.config(text="正在连接 Codex…",fg=MINT)
        self.generate.title="取消生成"
        self.generate.paint()
        self.app.root.after(300,self.poll)

    def cleanup(self):
        if self.temp:
            self.temp.cleanup()
            self.temp=None

    def stop(self):
        if self.worker and self.worker.poll() is None:
            self.stopped=True
            if os.name=="nt":
                subprocess.run(["taskkill","/T","/F","/PID",str(self.worker.pid)],
                               creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
            else:
                self.worker.terminate()

    def poll(self):
        code=self.worker.poll()
        try:
            msg=json.loads((self.job/"status.json").read_bytes())["message"]
        except (OSError,ValueError,KeyError):
            msg="请检查 Codex 登录状态和 Blender 路径。" if code else "正在准备…"
        if code is None:
            self.status.config(text=msg[:80])
            self.app.root.after(450,self.poll)
            return
        self.worker=None
        self.prompt.config(state="normal")
        self.generate.title="Codex 生成"
        self.generate.paint()
        try:
            if code:
                msg="已取消生成。" if self.stopped else "生成失败。"+msg[:75]
                self.status.config(text=msg,fg="#ffad87")
            else:
                result=json.loads((self.job/"result.json").read_bytes())
                if self.deleted:
                    self.toggle_bin()
                self.query.set("")
                self.reload(library.generated()/result["key"])
                self.app.shelf.refresh("全部素材")
                msg="「"+result["name"]+"」已存入素材库。点击「使用模型」打开实时预览。"
                self.status.config(text=msg,fg=MINT)
            if not self.app.worker:
                self.app.state.set(msg)
        finally:
            self.cleanup()
