"""Live editor, reusable project browser and persistent background render monitor."""
import json
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk, messagebox

from controls import Button, Toggle, BG, BOX, PANEL, MINT, MUTED, WHITE, font, px
import dispatch
import night
from library import LEVELS, PROJECTS, VIDEOS, setup
from movie import SCENES, write

ROOT=Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_bytes())


def clip(x,lo,hi):
    return min(hi,max(lo,x))


def duration_label(n):
    if n%60==0 and n<3600:
        return f"{n//60} 分钟"
    return " ".join(f"{v} {unit}" for v,unit in [(n//3600,"小时"),(n//60%60,"分"),(n%60,"秒")] if v)


def parse_duration(values):
    h,m,s=map(int,values)
    n=h*3600+m*60+s
    if not (0<=h<=3 and 0<=m<60 and 0<=s<60 and 1<=n<=10800):
        raise ValueError("时长超出范围")
    return n


def eta(value):
    if value is None:
        return "估算中"
    seconds=int(value)
    if seconds>=3600:
        return f"约 {seconds//3600} 时 {seconds//60%60} 分"
    return "正在合成" if seconds<=0 else f"约 {seconds//60} 分 {seconds%60:02} 秒"


def meter(info):
    if not info:
        return "未检测到 NVIDIA 显卡 · 可使用 CPU"
    return f"{info[0].replace('NVIDIA GeForce ','').replace(' Laptop GPU','')}   ·   已用显存 {info[1]/1024:.1f} / {info[2]/1024:.1f} GB"


from editing import Editing


class Workspace(Editing):
    def init_workspace(self):
        setup()
        self.live=None
        self.loop_id=self.save_id=self.draw_id=self.refine_id=None
        self.queue_window=None
        self.browser=None
        self.selected_model=None
        self.output_dir=tk.StringVar(value=str(VIDEOS))
        self.device=dispatch.gpu()
        self.recommended=dispatch.quality(None,self.device,False)["quality"]
        self.quality.set(self.recommended)
        self.xform=dict(dispatch.DEFAULT)
        self.playing=False
        self.advancing=False
        self.restore=False
        self.idx=0
        if any(r["state"] in ("working","waiting","retry","stopping") for r in dispatch.rows()):
            dispatch.wake()

    def make_editor(self):
        self.tools=tools=tk.Frame(self.right,bg=BG)
        self.video_line=line=tk.Frame(tools,bg=BG)
        line.pack(fill="x")
        self.playbtn=Button(line,"播放",self.toggle,76,32,"normal","play",13)
        self.playbtn.pack(side="left")
        self.timer=self.label(line,"",13)
        self.timer.pack(side="right",padx=(9,0))
        self.seek=self.slider(line,0,1,1,self.seek_to)
        self.seek.pack(side="left",fill="x",expand=True,padx=(9,0))
        row=tk.Frame(tools,bg=BG)
        row.pack(fill="x",pady=(9,0))
        self.label(row,"远近",13).pack(side="left")
        self.zoom=self.slider(row,.68,1.95,.01,self.adjust)
        self.zoom.pack(side="left",expand=True,fill="x",padx=(5,14))
        self.label(row,"亮度",13).pack(side="left")
        self.expose=self.slider(row,-1.8,1.8,.05,self.adjust)
        self.expose.pack(side="left",expand=True,fill="x",padx=5)
        Button(row,"复位",self.reset_view,56,30,"normal",size=13).pack(side="right")
        self.picture.bind("<ButtonPress-1>",self.select_hit)
        self.picture.bind("<B1-Motion>",self.move_hit)
        self.picture.bind("<ButtonRelease-1>",self.release_hit)
        self.picture.bind("<MouseWheel>",self.size_hit)
        self.picture.bind("<Button-3>",self.context_menu)
        self.picture.bind("<Button-2>",self.orbit_start)
        self.picture.bind("<B2-Motion>",self.orbit_move)
        self.picture.bind("<Shift-Button-1>",self.orbit_start)
        self.picture.bind("<Shift-B1-Motion>",self.orbit_move)
        self.picture.bind("<Control-Button-1>",self.press)
        self.picture.bind("<Control-B1-Motion>",self.pan)
        self.picture.bind("<Control-MouseWheel>",self.wheel)
        self.picture.bind("<Double-Button-1>",lambda e:self.expand() if self.live else None)

    def slider(self,parent,lo,hi,step,callback):
        value=tk.DoubleVar(parent,value=lo)
        scale=tk.Scale(parent,from_=lo,to=hi,resolution=step,showvalue=False,orient="horizontal",
                        length=px(72),sliderlength=px(16),width=px(12),highlightthickness=0,bd=0,bg=MINT,
                        troughcolor="#324654",activebackground=WHITE,variable=value)
        scale.value=value
        value.trace_add("write",lambda *_:callback(value.get()))
        return scale

    def duration_picker(self):
        win=self.window("视频时长",454,210,padding=136)
        self.label(win,"想拍多长？",19,WHITE,True).pack(anchor="w",padx=22,pady=(18,10))
        n=self.duration.get()
        def choose(seconds):
            win.destroy()
            self.duration.set(seconds)
        for group in [(6,12,20,30),(60,300,600,1800)]:
            row=tk.Frame(win,bg=PANEL)
            row.pack(fill="x",padx=18,pady=3)
            for seconds in group:
                btn=Button(row,duration_label(seconds),lambda s=seconds:choose(s),94,36,"option")
                btn.pack(side="left",padx=3,expand=True,fill="x")
                btn.flag("selected",n==seconds)
        self.label(win,"自定义时长   ·   最长 3 小时",13,WHITE,True).pack(anchor="w",padx=22,pady=(16,6))
        inputs=[]
        row=tk.Frame(win,bg=PANEL)
        row.pack(fill="x",padx=22)
        for value,unit in [(n//3600,"小时"),(n//60%60,"分"),(n%60,"秒")]:
            box=tk.Entry(row,width=5,bg=BOX,fg=WHITE,insertbackground=MINT,justify="center",
                         font=font(16),relief="flat")
            box.insert(0,str(value))
            box.pack(side="left",ipady=6)
            self.label(row,unit,13).pack(side="left",padx=(8,18))
            inputs.append(box)
        note=self.label(win,"超过 30 秒会自动分段，最后合成一个视频。",13)
        note.pack(anchor="w",padx=22,pady=(11,0))
        def apply(*args):
            try:
                choose(parse_duration([e.get().strip() or "0" for e in inputs]))
            except ValueError:
                note.config(text="请输入 1 秒到 3 小时，分钟和秒不超过 59。",fg="#ffbf89")
        Button(win,"使用此时长",apply,148,38,"primary").pack(side="bottom",anchor="e",padx=22,pady=15)
        win.bind("<Return>",apply)
        win.grab_set()

    def quality_picker(self):
        self.buttons=[item for item in self.buttons if item[0].winfo_exists()]
        win=self.window("确认生成",500,226,padding=204)
        info=dispatch.gpu()
        recommendation=dispatch.quality(None,info,False)["quality"]
        choice=tk.StringVar(value=recommendation)
        n=self.duration.get()
        detail=f"   ·   {(n+29)//30} 段自动合成" if n>30 else ""
        self.label(win,duration_label(n)+detail,18,WHITE,True).pack(anchor="w",padx=22,pady=(20,8))
        self.label(win,meter(info),13).pack(anchor="w",padx=22,pady=(0,12))
        opts=self.options(win,choice,[(v,k,"") for k,v in LEVELS.items()])
        opts.pack(fill="x",padx=20)
        self.label(win,"根据可用显存推荐「"+LEVELS[recommendation]+"」" if info else "默认选择高清画质",13,MINT).pack(anchor="w",padx=22,pady=(12,7))
        space=self.label(win,"",13)
        space.pack(anchor="w",padx=22)
        bedtime=tk.BooleanVar(value=False)
        off=tk.BooleanVar(value=False)
        def toggle(text,var):
            row=tk.Frame(win,bg=PANEL)
            row.pack(fill="x",padx=22,pady=(13,0))
            self.label(row,text,15,WHITE,True).pack(side="left")
            switch=Toggle(row,var)
            switch.pack(side="right")
            return switch
        toggle("睡前渲染",bedtime)
        temp=night.temperature()
        protection="自动防睡眠" if os.name=="nt" else "请在系统中关闭睡眠"
        heat="无法读取显卡温度" if temp is None else f"显卡 {temp}°C，过热时暂停"
        self.label(win,f"{protection}  ·  {heat}  ·  空间不足暂停",12).pack(anchor="w",padx=22,pady=(4,0))
        power=toggle("本次队列全部成功后关机",off)
        note=self.label(win,"",12)
        note.pack(anchor="w",padx=22,pady=(4,0))
        def submit():
            if off.get() and not messagebox.askyesno("确认自动关机",
                    "请先保存其他工作。队列全部成功后会倒计时 60 秒，可随时取消。确定启用？",parent=win,default="no"):
                return
            self.quality.set(choice.get())
            self.sync()
            win.destroy()
            self.submit_job(bedtime.get(),off.get())
        start=Button(win,"加入渲染队列",submit,188,42,"primary","play")
        start.pack(side="bottom",anchor="e",padx=20,pady=18)
        def refresh(*args):
            self.sync()
            cfg=dispatch.quality(choice.get(),info,False)
            cfg.update(seconds=n,fps=24,scene=read(self.job/"config.json")["scene"])
            need=night.estimate(cfg)+2*(self.job/"scene.blend").stat().st_size
            try:
                avail=night.free(self.output_dir.get())
            except OSError:
                avail=0
            space.config(text=f"预计需要 {need/night.GIB:.1f} GB   ·   可用 {avail/night.GIB:.1f} GB"+
                         ("，请更换目录" if avail<need else ""),fg=MUTED if avail>=need else "#ffbf89")
            start.active(avail>=need)
            start.title="开始睡前渲染" if bedtime.get() else "加入渲染队列"
            start.paint()
            enabled=bedtime.get() and os.name=="nt"
            if not enabled:
                off.set(False)
            power.active(enabled)
            note.config(text="关机前倒计时 60 秒。新增、暂停或失败会取消关机。" if enabled else
                        "默认保持开机。启用睡前渲染后可选择关机。" if os.name=="nt" else "自动关机仅支持 Windows。")
        choice.trace_add("write",refresh)
        bedtime.trace_add("write",refresh)
        refresh()
        win.grab_set()

    def press(self,e):
        if self.live:
            self.anchor=e.x,e.y,self.xform["x"],self.xform["y"]
        else:
            self.expand()

    def pan(self,e):
        if self.live and hasattr(self,"anchor"):
            x,y,a,b=self.anchor
            self.xform.update(x=clip(a+(e.x-x)/self.image.width(),-.36,.36),
                              y=clip(b-(e.y-y)/self.image.height(),-.36,.36))
            self.redraw()

    def wheel(self,e):
        if self.live:
            self.zoom.set(self.zoom.get()+(.06 if e.delta>0 else -.06))

    def adjust(self,*_):
        if self.live and not self.restore:
            self.mark("camera")
            self.xform.update(zoom=self.zoom.value.get(),ev=self.expose.value.get())
            self.redraw()

    def reset_view(self):
        self.mark()
        self.xform.update(dispatch.DEFAULT,lift=0)
        self.sync_edit()
        self.camera_view()

    def save_view(self):
        if self.save_id:
            self.root.after_cancel(self.save_id)
        self.save_id=None
        if self.live:
            write(self.job/"composition.json",self.xform)

    def redraw(self):
        if self.save_id:
            self.root.after_cancel(self.save_id)
        self.save_id=self.root.after(300,self.save_view)
        if not self.draw_id:
            self.draw_id=self.root.after_idle(self.draw_live)

    def draw_live(self,fine=False):
        if not fine:
            if self.draw_id:
                self.root.after_cancel(self.draw_id)
            self.draw_id=None
        if self.refine_id:
            self.root.after_cancel(self.refine_id)
            self.refine_id=None
        if not self.live:
            return
        from PIL import ImageTk, Image
        im=self.live.draw(self.idx,self.xform,fine=fine)
        factor=max(.01,min((self.stage.winfo_width()-2)/im.width,(self.stage.winfo_height()-2)/im.height))
        self.image=ImageTk.PhotoImage(im.resize((max(1,int(im.width*factor)),max(1,int(im.height*factor))),
                                               Image.Resampling.LANCZOS if fine else Image.Resampling.BILINEAR))
        self.picture.configure(image=self.image)
        self.badge.config(text="预览前 30 秒" if self.duration.get()>30 else "精细预览" if fine else "实时预览")
        if not fine and not self.playing and self.hd:
            self.refine_id=self.root.after(180,self.draw_live,True)
        self.timer.config(text=f"{self.idx/self.live.meta['fps']:.1f} / {self.live.frames/self.live.meta['fps']:.0f} 秒")

    def seek_to(self,value):
        if self.live and not self.restore and not self.advancing:
            self.idx=int(float(value))
            if self.playing:
                self.started=time.monotonic()-self.idx/self.live.meta["fps"]
            if not self.draw_id:
                self.draw_id=self.root.after_idle(self.draw_live)

    def toggle(self):
        if not self.live:
            return
        self.playing=not self.playing
        self.playbtn.title="暂停" if self.playing else "播放"
        self.playbtn.paint()
        if self.playing:
            if self.refine_id:
                self.root.after_cancel(self.refine_id)
                self.refine_id=None
            self.started=time.monotonic()-self.idx/self.live.meta["fps"]
            self.tick()
        elif self.loop_id:
            self.root.after_cancel(self.loop_id)
            self.loop_id=None
            self.refine_id=self.root.after(1,self.draw_live,self.hd)

    def tick(self):
        if self.playing and self.live:
            now=time.monotonic()
            fps=self.live.meta["fps"]
            self.idx=int((now-self.started)*fps)%self.live.frames
            self.advancing=True
            self.seek.set(self.idx)
            self.advancing=False
            if self.draw_id:
                self.root.after_cancel(self.draw_id)
            self.draw_live()
            # Keep the UI responsive even when the GPU needs longer than one frame.
            wait=max(8,round(1000*(1/fps-(time.monotonic()-now))))
            self.loop_id=self.root.after(wait,self.tick)

    def leave_live(self):
        if not self.live:
            return
        if self.playing:
            self.toggle()
        for name in ("draw_id","save_id","refine_id"):
            ident=getattr(self,name)
            if ident:
                self.root.after_cancel(ident)
                setattr(self,name,None)
        self.save_view()
        self.live.close()
        self.live=None
        self.exit_edit()
        self.picture.config(cursor="hand2")
        self.tools.grid_forget()
        self.context.config(text="点击下方场景可替换描述")

    def open_project(self,job):
        if self.worker:
            return
        self.leave_live()
        try:
            from viewer import View
            cfg=read(job/"config.json")
            brief=read(job/"brief.json")
            self.selected_model=(brief["asset_id"],brief["text"]) if brief.get("asset_id") else None
            self.job=job
            self.restore=True
            self.cover=None
            self.set_texts(brief.get("original",brief["text"]),brief.get("draft",""),brief.get("use_draft",False))
            self.vertical.set(brief["vertical"])
            self.duration.set(brief["seconds"])
            self.ai.set(brief["codex"])
            self.approved=self.brief()
            self.idx=0
            self.xform=dict(dispatch.DEFAULT)
            if (job/"composition.json").exists():
                self.xform.update(read(job/"composition.json"))
            import resources
            viewport=resources.index(self.tool.get(),job)
            self.live=View(viewport,cfg["scene"],cfg["weather"])
            self.seek.configure(to=self.live.frames-1)
            self.seek.set(0)
            self.zoom.set(self.xform["zoom"])
            self.expose.set(self.xform["ev"])
        except ImportError:
            self.switch("error")
            self.state.set("缺少预览组件。请在程序目录运行 python -m pip install -r requirements.txt，再从「我的项目」打开。")
            return
        except Exception as e:
            self.switch("error")
            self.state.set("无法打开实时预览，请检查显卡和预览组件。"+str(e)[:90])
            return
        finally:
            self.restore=False
        self.changed()
        self.picture.config(cursor="fleur")
        self.begin_edit(cfg)
        self.tools.grid(row=3,column=0,rowspan=2,sticky="ew",pady=(4,6))
        self.caption.config(text=SCENES[cfg["scene"]])
        self.switch("ready")
        self.context.pack(side="right")
        self.badge.config(text="预览前 30 秒" if cfg["seconds"]>30 else "实时预览")
        self.subtitle.config(text="成片 "+duration_label(cfg["seconds"])+" · 自动分段" if cfg["seconds"]>30
                             else "拖动物体 · 滚轮缩放 · 右键操作")
        self.context.config(text="按住 Shift 拖动环视")
        self.root.update_idletasks()
        self.draw_live()
        self.state.set(("成片 "+duration_label(cfg["seconds"])+"，预览开头 30 秒。确认后点「生成视频」。")
                       if cfg["seconds"]>30 else "构图自动保存到「我的项目」，确认满意后再生成视频。")

    def submit_job(self,bedtime=False,poweroff=False):
        if not self.live or self.approved!=self.brief():
            self.state.set("请重新打开预览，再加入队列。")
            return
        try:
            dispatch.enqueue(self.job,self.tool.get(),self.xform,self.quality.get(),Path(self.output_dir.get()),
                             bedtime=bedtime,poweroff=poweroff)
            self.state.set("已加入后台队列，可以继续修改画面，或新建其他任务。")
            self.queue_panel()
        except (OSError,ValueError) as e:
            messagebox.showerror("无法提交",str(e),parent=self.root)

    def window(self,title,w,h,padding=0):
        win=tk.Toplevel(self.root,bg=PANEL)
        win.title("OrbitForge · "+title)
        w,h=min(px(w),win.winfo_screenwidth()-25),min(px(h)+padding,win.winfo_screenheight()-88)
        x=max(0,min(win.winfo_screenwidth()-w-12,self.root.winfo_rootx()+(self.root.winfo_width()-w)//2))
        y=max(0,min(win.winfo_screenheight()-h-64,self.root.winfo_rooty()+(self.root.winfo_height()-h)//2))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(w,h)
        win.bind("<Escape>",lambda e:win.destroy())
        return win

    def table(self,win,cols):
        frame=tk.Frame(win,bg=PANEL)
        frame.pack(fill="both",expand=True,padx=18,pady=12)
        style=ttk.Style()
        style.theme_use("clam")
        style.configure("Projects.Treeview",rowheight=px(36),font=font(13),foreground=WHITE,
                        fieldbackground=BG,background=BG,borderwidth=0)
        style.map("Projects.Treeview",background=[("selected","#24594d")],foreground=[("selected",WHITE)])
        style.configure("Projects.Treeview.Heading",background=BOX,foreground=MUTED,
                        padding=7,font=font(13,True),relief="flat")
        tv=ttk.Treeview(frame,columns=[x for x,w in cols],height=4,show="headings",style="Projects.Treeview",selectmode="browse")
        for key,width in cols:
            tv.heading(key,text=key)
            tv.column(key,width=px(width),anchor="w",stretch=True)
        scroll=ttk.Scrollbar(frame,command=tv.yview)
        scroll.pack(side="right",fill="y")
        tv.config(yscrollcommand=scroll.set)
        tv.pack(side="left",fill="both",expand=True)
        return tv

    def collection(self,assets=False):
        if assets:
            from asset_browser import AssetBrowser
            if not self.browser:
                self.browser=AssetBrowser(self)
            self.browser.show()
            return
        win=self.window("我的项目",780,470)
        self.label(win,"我的项目",18,WHITE,True).pack(anchor="w",padx=20,pady=(16,4))
        self.label(win,"双击项目，直接继续调整画面，无需重新选景。",13).pack(anchor="w",padx=20)
        tv=self.table(win,[("场景",105),("描述",335),("时长",65),("建立时间",150)])
        folders={}
        for path in sorted(PROJECTS.glob("*/viewport/view.json"),key=lambda f:f.stat().st_mtime,reverse=True):
            folder=path.parent.parent
            if not (folder/"scene.blend").exists():
                continue
            try:
                cfg=read(folder/"config.json")
                text=read(folder/"brief.json")["text"]
                folders[tv.insert("","end",values=(SCENES[cfg["scene"]],text[:24],str(cfg["seconds"])+" 秒",
                     time.strftime("%m-%d  %H:%M",time.localtime(path.stat().st_mtime))))]=folder
            except (OSError,ValueError,KeyError):
                continue
        def use(*args):
            if tv.selection() and not self.worker:
                folder=folders[tv.selection()[0]]
                win.destroy()
                self.open_project(folder)
        tv.bind("<Double-1>",use)
        bar=tk.Frame(win,bg=PANEL)
        bar.pack(fill="x",padx=18,pady=(0,15))
        Button(bar,"打开目录",lambda:self.open_path(PROJECTS)).pack(side="left")
        Button(bar,"继续编辑",use,115,37,"primary").pack(side="right")

    def queue_panel(self):
        if self.queue_window and self.queue_window.winfo_exists():
            self.queue_window.deiconify()
            self.queue_window.lift()
            return
        win=self.queue_window=self.window("渲染队列",812,480)
        self.label(win,"渲染队列",18,WHITE,True).pack(anchor="w",padx=18,pady=(18,4))
        info=self.label(win,meter(self.device),13,MINT)
        info.pack(anchor="w",padx=18)
        tv=self.table(win,[("任务",250),("状态",116),("已完成",144),("预计剩余",126),("恢复次数",76)])
        notice=self.label(win,"",12)
        notice.pack(padx=18,anchor="w")
        bar=tk.Frame(win,bg=PANEL)
        bar.pack(fill="x",padx=18,pady=14)
        tasks={}
        def act(action):
            if not tv.selection():
                return
            uid=tv.selection()[0]
            row=tasks[uid]
            if action in ("pause","resume"):
                dispatch.control(uid,action)
            else:
                folder=Path(row["folder"])
                self.open_path(folder/row["notice"] if action=="play" and row["state"]=="done" else folder)
        for label,op in [("暂停","pause"),("继续 / 重试","resume"),("打开文件夹","folder"),("播放成片","play")]:
            Button(bar,label,lambda key=op:act(key),118).pack(side="left",padx=3)
        cancel=Button(bar,"取消自动关机",dispatch.disarm,142,36,"normal")
        def refresh(i=0):
            if not win.winfo_exists():
                return
            if i%5==0:
                temp=night.temperature()
                info.config(text=meter(dispatch.gpu())+("   ·   温度不可用" if temp is None else f"   ·   {temp}°C"))
            if dispatch.armed():
                cancel.pack(side="right")
            else:
                cancel.pack_forget()
            for row in reversed(dispatch.rows()):
                uid=row["id"]
                tasks[uid]=row
                st=row["state"]
                hot=st=="working" and (Path(row["folder"])/"hot.flag").exists()
                values=(row["title"],"等待降温" if hot else dispatch.STATES[st],f"{row['done']} / {row['total']}",
                        eta(row["eta"]) if st=="working" and not hot else "—",row["attempts"])
                if tv.exists(uid):
                    tv.item(uid,values=values)
                else:
                    tv.insert("",0,iid=uid,values=values)
            if tasks and not tv.selection():
                tv.selection_set(tv.get_children()[0])
            row=tasks.get(tv.selection()[0]) if tv.selection() else None
            notice.config(text=(row["notice"][:75] if row and row["notice"] else
                                "关闭此窗口或工作台不会取消后台队列。暂停会等待当前帧保存。"))
            win.refresh_id=win.after(900,refresh,i+1)
        refresh()
        win.bind("<Destroy>",lambda event:win.after_cancel(win.refresh_id) if event.widget==win else None)
