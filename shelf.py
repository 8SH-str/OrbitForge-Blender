"""Paged asset thumbnails and drag-and-drop into the central viewport."""
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import resources
from controls import BG,PANEL,BOX,WHITE,MUTED,MINT,EDGE,Button,font,px,photo
import library


class Shelf:
    def __init__(self,app):
        self.app=app
        self.mode="选场景"
        self.offset=0
        self.data=[]
        self.pictures={}
        self.executor=ThreadPoolExecutor(max_workers=1)
        self.pending=None
        self.timer=None
        self.failed=set()
        bar=tk.Frame(app.dock,bg=BG)
        bar.grid(row=0,column=0,sticky="ew",pady=(0,5))
        self.bar=bar
        self.tabs=[]
        for title in ("选场景","全部素材","收藏"):
            b=Button(bar,title,lambda t=title:self.refresh(t),82,30,"option",size=13)
            b.pack(side="left",padx=(0,5))
            self.tabs.append(b)
        Button(bar,"＋ 导入",app.import_asset,84,30,"ghost",size=13).pack(side="left")
        Button(bar,"Codex 生成",lambda:app.collection(True),108,30,"ghost",size=13).pack(side="left")
        self.next=Button(bar,"›",lambda:self.page(1),35,30,size=19)
        self.next.pack(side="right")
        self.prev=Button(bar,"‹",lambda:self.page(-1),35,30,size=19)
        self.prev.pack(side="right",padx=3)
        self.query=tk.StringVar()
        self.search=tk.Entry(bar,textvariable=self.query,width=15,font=font(13),bg=PANEL,fg=WHITE,
                             insertbackground=MINT,relief="flat",highlightthickness=1,highlightbackground=EDGE)
        self.search.pack(side="right",ipady=px(5),padx=6)
        app.label(bar,"搜索",13).pack(side="right")
        self.query.trace_add("write",self.filter)
        self.info=app.label(bar,"",12,MUTED)
        self.info.pack(side="left",padx=10)
        self.tiles=tk.Frame(app.dock,bg=BG,height=px(112))
        self.tiles.grid(row=1,column=0,sticky="ew")
        self.tiles.pack_propagate(False)
        self.tiles.bind("<Configure>",self.resize)
        self.n=6
        self.refresh(self.mode)

    def resize(self,event):
        n=max(3,event.width//px(142))
        if self.n!=n:
            self.n=n
            self.offset=0
            self.draw()

    def refresh(self,mode=None):
        self.offset=0
        self.mode=mode or self.mode
        if self.mode=="选场景":
            self.tiles.grid_remove()
            self.app.strip.grid()
            self.info.config(text="选择场景可替换描述")
            if self.query.get():
                self.query.set("")
        else:
            self.app.strip.grid_remove()
            self.tiles.grid()
            self.data=library.items()
            self.stars=library.stars()
            self.data.sort(key=lambda a:(a.source=="Poly Haven",a.kind!="模型",a.name))
        for b in self.tabs:
            b.flag("selected",b.title==self.mode)
        self.draw()

    def filter(self,*_):
        self.offset=0
        if self.mode=="选场景" and self.query.get():
            self.refresh("全部素材")
        else:
            self.draw()

    def page(self,step):
        self.offset=max(0,self.offset+self.n*step)
        self.draw()

    def draw(self):
        self.prev.active(False)
        self.next.active(False)
        if self.mode=="选场景":
            return
        for w in self.tiles.winfo_children():
            w.destroy()
        data=[a for a in self.data if a.matches(self.query.get()) and
              (self.mode!="收藏" or a.folder.name in self.stars)]
        self.offset=min(self.offset,max(0,(len(data)-1)//self.n)*self.n)
        self.prev.active(self.offset>0)
        self.next.active(len(data)>self.offset+self.n)
        self.info.config(text=f"{len(data)} 项   ·   拖入画面添加，右键查看更多")
        if not data:
            self.app.label(self.tiles,"没有匹配的素材。可以导入本地模型，或让 Codex 生成。",14).pack(pady=px(28))
        for a in data[self.offset:self.offset+self.n]:
            tile=tk.Canvas(self.tiles,bg=PANEL,width=px(137),highlightthickness=1,highlightbackground=EDGE,
                           cursor="hand2",bd=0)
            tile.pack(side="left",fill="y",padx=(0,6))
            tile.bind("<Configure>",lambda e,x=a:self.paint(e.widget,x))
            tile.bind("<Button-1>",lambda e,x=a:self.press(e,x))
            tile.bind("<B1-Motion>",self.motion)
            tile.bind("<ButtonRelease-1>",lambda e,x=a:self.drop(e,x))
            tile.bind("<Button-3>",lambda e,x=a:self.app.asset_menu(e,x))
            tile.bind("<Enter>",lambda e:e.widget.config(highlightbackground=MINT))
            tile.bind("<Leave>",lambda e:e.widget.config(highlightbackground=EDGE))
        self.waiting=data[self.offset:self.offset+self.n]
        if not self.timer:
            self.timer=self.app.root.after(600,self.thumbnails)

    def thumbnails(self):
        self.timer=None
        if self.pending:
            future,a=self.pending
            if not future.done():
                self.timer=self.app.root.after(350,self.thumbnails)
                return
            self.pending=None
            try:
                self.pictures[a.folder.name]=future.result()/"thumbnail.png"
            except Exception:
                self.failed.add(a.folder)
            if self.mode!="选场景":
                for tile,asset in zip(self.tiles.winfo_children(),self.waiting):
                    if a==asset:
                        self.paint(tile,asset)
        if self.mode=="选场景" or not self.tiles.winfo_viewable():
            return
        exe=self.app.tool.get()
        if not Path(exe).is_file():
            return
        for asset in self.waiting:
            if (asset.kind=="模型" and asset.source=="Poly Haven" and
                    asset.folder not in self.failed and asset.folder.name not in self.pictures):
                if not self.app.busy and not self.app.playing:
                    self.pending=(self.executor.submit(resources.model_cache,exe,asset),asset)
                self.timer=self.app.root.after(450,self.thumbnails)
                return

    def paint(self,c,a):
        w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<30:
            return
        c.delete("all")
        h-=px(25)
        c.create_rectangle(0,0,w,h,fill="#202b32",outline="")
        image=self.pictures.get(a.folder.name,a.image)
        if a.kind=="环境光":
            try:
                import environment
                from PIL import ImageTk
                env=a.folder/"sky.hdr"
                im=environment.thumbnail(env,env.stat().st_mtime_ns).copy()
                im.thumbnail((w-2,h-2))
                c.img=ImageTk.PhotoImage(im)
                c.create_image(w/2,h/2,image=c.img)
                image=True
            except (OSError,ValueError):
                pass
        if image and image is not True:
            try:
                c.img=photo(image,w-2,max(1,h-2))
                c.create_image(w/2,h/2,image=c.img)
            except (ValueError,OSError,tk.TclError):
                image=None
        if not image:
            c.create_text(w/2,h/2,text=a.kind,font=font(14),fill=MUTED)
        c.create_text(px(7),h+px(12),text=a.name[:9],anchor="w",font=font(12),fill=WHITE)
        star=a.folder.name in self.stars
        c.create_text(w-px(13),h+px(12),text="★" if star else "☆",fill=MINT if star else MUTED,font=font(16))

    def press(self,e,a):
        self.start=(e.x_root,e.y_root)
        self.star=e.y>e.widget.winfo_height()-px(25) and e.x>e.widget.winfo_width()-px(29)

    def motion(self,e):
        e.widget.configure(cursor="plus")

    def drop(self,e,a):
        e.widget.configure(cursor="hand2")
        if self.star:
            self.app.star_asset(a)
            return
        picture=self.app.picture
        u,v=self.app.coords(e.x_root-picture.winfo_rootx(),e.y_root-picture.winfo_rooty())
        if self.app.live and 0<=u<=1 and 0<=v<=1:
            self.app.attach_asset(a,(u,v))
        elif abs(e.x_root-self.start[0])+abs(e.y_root-self.start[1])<px(10):
            if self.app.live:
                self.app.attach_asset(a)
            elif a.kind=="模型":
                self.app.try_shot(a.folder.name,a.name)
            else:
                self.app.state.set("请先打开三维预览，再拖入贴图或环境光。")
