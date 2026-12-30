"""Three-pane editor. Background work never touches Tk or its OpenGL context."""
import copy
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import uuid

import changes
import dispatch
import library
import resources
from controls import BG,PANEL,WHITE,MINT,MUTED,EDGE,BOX,Button,font,px,photo
from movie import write
from shelf import Shelf

ROOT=Path(__file__).resolve().parent


def name_of(key):
    return {"Singletrack":"山地小径","Pine grove":"松林","Plane":"地面","Cube":"方块",
            "ring":"圆环","cylinder":"圆柱","rounded_box":"圆角块","box":"方块","sphere":"球体",
            "Body":"车身","Glass":"玻璃","cone":"圆锥","Ridge":"山脊",
            "grass":"草丛","conifer":"松树","fern":"蕨类","rocks":"岩石","Canopy":"树冠",
            "Spindle":"枝干","Trail":"小路","Trim":"装饰"}.get(key.split(".")[0],key.split(".")[0])+(
            " "+key.split(".")[-1] if "." in key else "")


def proof_frame(job,exe,edits,index,level):
    with tempfile.TemporaryDirectory(prefix=".proof-",dir=job) as tmp:
        folder=Path(tmp)
        cfg=json.loads((job/"config.json").read_bytes())
        cfg.update(dispatch.quality(level,dispatch.gpu(),cfg["height"]>cfg["width"]))
        cfg.update(proof=index,edits=edits)
        changes.snapshot(job,folder,edits)
        shutil.copyfile(job/"scene.blend",folder/"input.blend")
        write(folder/"config.json",cfg)
        cmd=[exe,"-b","--disable-autoexec",str(folder/"input.blend"),"--python-exit-code","1",
             "-P",str(ROOT/"render_frames.py"),"--","--managed","--proof"]
        if cfg["device"]=="cpu":
            cmd.append("--cpu")
        with (job/"proof.log").open("wb") as log:
            result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=600,
                                  creationflags=dispatch.HIDDEN)
        if result.returncode or not (folder/"proof.png").is_file():
            raise ValueError("单帧渲染失败，详见项目中的 proof.log")
        (folder/"proof.png").replace(job/"proof.png")
        return job/"proof.png"


class Editing:
    def build_workbench(self,bottom):
        self.busy=False
        self.hd=True
        self.selected=None
        self.history=[]
        self.pending={}
        self.controls={}
        self.hide_left=self.hide_right=False
        self.narrow=False
        self.executor=ThreadPoolExecutor(max_workers=1)
        self.shelf=Shelf(self)
        self.gpu_info=self.label(bottom,self.device[0].replace("NVIDIA GeForce ","").replace(" Laptop GPU","")+
                    f"  ·  {self.device[1]/1024:.1f}/{self.device[2]/1024:.0f} GB" if self.device else "CPU",12,MINT)
        self.gpu_info.pack(side="right",before=self.info,padx=12)
        self.gpu_text=self.gpu_info["text"]
        self.refresh_meter()
        self.root.bind("<Destroy>",self.detach_workbench,add="+")
        self.status_caption=self.label(bottom,"",12,MUTED)
        self.status_caption.pack(side="right",before=self.info,padx=5)
        self.chat=chat=tk.Frame(self.body,bg=PANEL,highlightthickness=1,highlightbackground=EDGE)
        chat.grid_propagate(False)
        chat.pack_propagate(False)
        self.label(chat,"Codex 助手",18,WHITE,True).pack(anchor="w",padx=15,pady=(13,7))
        self.label(chat,"继续调整当前场景，保留其他设置",13).pack(anchor="w",padx=15)
        self.transcript=tk.Text(chat,bg=PANEL,fg=WHITE,bd=0,highlightthickness=0,wrap="char",font=font(14),
                                spacing2=4,spacing3=10,height=3,width=8,state="disabled",cursor="arrow")
        self.transcript.tag_config("codex",foreground=MINT)
        self.transcript.tag_config("user",foreground=WHITE)
        self.transcript.pack(fill="both",expand=True,padx=15,pady=10)
        self.command=tk.Text(chat,height=3,width=10,bg=BG,fg=WHITE,relief="flat",font=font(14),
                             wrap="char",insertbackground=MINT,padx=9,pady=10,undo=True)
        self.command.pack(fill="x",padx=14)
        self.command.bind("<Control-Return>",lambda e:self.send_edit())
        self.label(chat,"发送会使用 Codex 额度   ·   Ctrl + Enter",12).pack(anchor="w",padx=14,pady=6)
        row=tk.Frame(chat,bg=PANEL)
        row.pack(fill="x",padx=12,pady=(0,12))
        Button(row,"返回描述",self.back,88,37,"normal",size=13).pack(side="left")
        self.send=Button(row,"发送修改",self.send_edit,138,37,"primary","arrow")
        self.send.pack(side="right")
        self.panel=panel=tk.Frame(self.body,bg=PANEL,highlightbackground=EDGE,highlightthickness=1)
        panel.grid(row=0,column=2,sticky="nsew",padx=(12,0))
        panel.pack_propagate(False)
        self.label(panel,"场景管理",16,WHITE,True).pack(anchor="w",padx=12,pady=(10,4))
        self.objectlist=tk.Listbox(panel,height=3,width=10,exportselection=False,fg=WHITE,bg=BG,font=font(13),
                     selectbackground="#24594d",selectforeground=MINT,activestyle="none",bd=0,highlightthickness=0)
        self.objectlist.pack(fill="both",expand=True,padx=10)
        self.objectlist.bind("<<ListboxSelect>>",self.choose_object)
        self.objectlist.bind("<Button-3>",self.context_menu)
        self.objectlist.bind("<Delete>",lambda e:self.remove_object())
        row=tk.Frame(panel,bg=PANEL)
        row.pack(fill="x",padx=10,pady=4)
        Button(row,"材质",self.finish_menu,58,27,"normal",size=12).pack(side="left")
        Button(row,"旋转",lambda:self.alter("angle",15),58,27,"normal",size=12).pack(side="left",padx=4)
        Button(row,"删除",self.remove_object,58,27,"normal",size=12).pack(side="right")
        self.label(panel,"画面设置",15,WHITE,True).pack(anchor="w",padx=11,pady=(6,3))
        for title,key,values in [("风格","style",changes.STYLES),("天气","weather",changes.WEATHER),
                                ("时间","time",changes.LIGHT)]:
            row=tk.Frame(panel,bg=PANEL)
            row.pack(fill="x",padx=10,pady=2)
            self.label(row,title,13).pack(side="left")
            b=Button(row,"",lambda:None,131,29,"normal",size=13)
            b.cmd=lambda w=b,f=key,v=values:self.choices(w,f,v)
            b.pack(side="right")
            self.controls[key]=(b,values)
        for title,key,a,b,step in [("太阳","sun",-180,180,5),("雾气","fog",0,3,.05),
                                   ("风力","wind",0,1.5,.05),("植被","density",.25,2,.05)]:
            row=tk.Frame(panel,bg=PANEL)
            row.pack(fill="x",padx=10,pady=3)
            self.label(row,title,13).pack(side="left")
            slider=self.slider(row,a,b,step,lambda x,k=key:self.setting(k,x))
            slider.pack(side="right",fill="x",expand=True,padx=(12,1))
            self.controls[key]=(slider,None)
        row=tk.Frame(panel,bg=PANEL)
        row.pack(fill="x",padx=10,pady=(4,9))
        for text,key in [("景深","focus"),("光束","rays"),("动感","blur")]:
            b=Button(row,text,lambda k=key:self.setting(k,not self.option(k)),60,28,"option",size=12)
            b.pack(side="left",expand=True)
            self.controls[key]=(b,True)
        self.label(panel,"景深、光束、动感请看成片单帧",11).pack(pady=(0,6))
        self.side_bar=tk.Frame(self.right,bg=BG)
        self.side_bar.grid(row=5,column=0,sticky="ew",pady=(4,0))
        Button(self.side_bar,"助手",lambda:self.fold("left"),62,28,"ghost",size=13).pack(side="left")
        Button(self.side_bar,"场景管理",lambda:self.fold("right"),90,28,"ghost",size=13).pack(side="right")
        Button(self.side_bar,"回到拍摄视角",self.camera_view,115,28,"ghost",size=13).pack(side="left",padx=3)
        self.dock_toggle=Button(self.side_bar,"素材栏",self.toggle_dock,75,28,"ghost",size=13)
        self.dock_toggle.pack(side="right")
        self.root.bind("<Control-z>",self.undo)
        self.root.bind("<Control-s>",lambda e:self.save_project())
        self.root.bind("<Escape>",lambda e:self.camera_view())
        self.inspect()
        self.list_objects()

    def fold(self,side):
        if side=="left":
            self.hide_left=not self.hide_left
        else:
            self.hide_right=not self.hide_right
            if self.narrow and not self.hide_right:
                self.hide_left=True
        self.arrange(self.root.winfo_width(),self.small,True)

    def refresh_meter(self):
        if self.root.winfo_viewable() and not self.busy:
            info=dispatch.gpu()
            if info:
                self.gpu_text=info[0].replace("NVIDIA GeForce ","").replace(" Laptop GPU","")+f"  ·  {info[1]/1024:.1f}/{info[2]/1024:.0f} GB"
                self.gpu_info.config(text="" if self.narrow else self.gpu_text)
        self.meter_id=self.root.after(9000,self.refresh_meter)

    def detach_workbench(self,event):
        if event.widget is self.root:
            for handle in (self.meter_id,self.save_id,self.draw_id,self.refine_id,self.loop_id,self.shelf.timer):
                if handle:
                    self.root.after_cancel(handle)
            self.executor.shutdown(wait=False,cancel_futures=True)
            self.shelf.executor.shutdown(wait=False,cancel_futures=True)

    def toggle_dock(self):
        if self.dock.winfo_manager():
            self.dock.grid_remove()
        else:
            self.dock.grid()

    def arrange(self,width,compact,keep=False):
        small=width<px(1150)
        if not keep and small!=self.narrow:
            self.hide_right=small
        self.narrow=small
        if small and not self.hide_left:
            self.hide_right=True
        self.body.columnconfigure(0,minsize=0 if self.hide_left else px(330))
        self.body.columnconfigure(2,minsize=0 if self.hide_right else px(232))
        self.left.grid_remove()
        self.chat.grid_remove()
        if not self.hide_left:
            (self.chat if self.live else self.left).grid(row=0,column=0,sticky="nsew")
        if self.hide_right:
            self.panel.grid_remove()
        else:
            self.panel.grid()
        if compact and not keep and not self.live:
            self.dock.grid_remove()
        elif not compact and not keep:
            self.dock.grid()
        self.shelf.tiles.config(height=px(90 if compact else 112))
        self.gpu_info.config(text="" if small else self.gpu_text)
        self.info.config(wraplength=max(px(300),width-px(500)))

    def option(self,k):
        return self.xform["look"][k] if self.live else self.pending.get(k,changes.look("sun")[k])

    def inspect(self):
        before=self.restore
        self.restore=True
        for k,(widget,values) in self.controls.items():
            val=self.option(k)
            if values is True:
                widget.flag("selected",val)
            elif values:
                widget.title=values[val]+"   ▾" if self.live or k in self.pending else "跟随描述   ▾"
                widget.paint()
            else:
                widget.set(val)
        self.restore=before

    def choices(self,widget,key,values):
        menu=tk.Menu(self.root,tearoff=0,bg=PANEL,fg=WHITE,font=font(14))
        for k,t in values.items():
            menu.add_command(label=t,command=lambda value=k:self.setting(key,value))
        menu.tk_popup(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height())

    def setting(self,key,value):
        if self.restore:
            return
        if self.live:
            self.mark(key)
            options=self.xform["look"]
        else:
            options=self.pending
        options[key]=value
        if key=="weather" and value=="sunset":
            options["time"]="dusk"
        if key=="time" and value!="dusk" and options.get("weather")=="sunset":
            options["weather"]="sun"
        self.inspect()
        if self.live:
            self.redraw()
            self.state.set("已更新。需要检查真实光影时，点「成片单帧」。")
        else:
            self.state.set("打开实时预览时将应用这些设置。")

    def begin_edit(self,cfg):
        self.xform.setdefault("look",changes.look(cfg["weather"]))
        self.xform.setdefault("objects",{})
        self.xform.setdefault("ride",cfg["scene"]=="ride")
        if getattr(self,"pending_job",None)==self.job:
            self.xform["look"].update(self.pending)
            self.pending_job=None
            self.pending={}
        self.selected=None
        self.history=[]
        self.mode="ready"
        self.arrange(self.root.winfo_width(),self.small,True)
        self.transcript.config(state="normal")
        self.transcript.delete("1.0","end")
        self.command.delete("1.0","end")
        self.say("当前镜头\n"+self.brief()["text"],"user")
        if cfg["scene"]=="ride" and "pace_0" in cfg:
            pace={"gentle":"慢行","flow":"匀速","fast":"加速"}
            bend={"wide":"缓弯","normal":"常规弯","winding":"连续弯"}
            self.say("全程路线分五个控制点\n"+" → ".join(
                pace[cfg[f"pace_{i}"]]+"·"+bend[cfg[f"bend_{i}"]] for i in range(5)))
        self.say("告诉我想改哪里，例如「把雾调薄一点，保留其他设置」。要改物体，请先在画面里选中它。")
        self.shelf.refresh("全部素材")
        self.sync_edit()
        self.dock.grid()
        self.status_caption.config(text="自动保存")
        self.save_view()

    def exit_edit(self):
        self.arrange(self.root.winfo_width(),self.small)
        self.shelf.refresh("选场景")
        self.inspect()
        self.status_caption.config(text="")
        self.list_objects()
        self.export.active(False)
        self.proof_btn.active(False)

    def mark(self,group=None):
        if not self.live:
            return
        now=time.monotonic()
        if not (group and self.history and self.history[-1][1]==group and now-self.last_mark<.5):
            self.history.append((copy.deepcopy(self.xform),group))
            del self.history[:-40]
        self.last_mark=now

    def undo(self,event=None):
        if event and isinstance(event.widget,(tk.Entry,tk.Text)):
            return
        if self.history and self.live:
            self.xform=self.history.pop()[0]
            self.selected=None
            self.sync_edit()
            self.state.set("已撤销上一次调整。")
        return "break"

    def sync_edit(self):
        self.restore=True
        self.zoom.set(self.xform["zoom"])
        self.expose.set(self.xform["ev"])
        self.inspect()
        self.restore=False
        self.live.selected=self.selected
        self.list_objects()
        self.redraw()

    def new_project(self):
        if self.worker or self.busy:
            return
        self.back()
        self.clear()
        self.pending={}
        self.selected_model=None
        self.job=None
        self.hide_left=False
        self.arrange(self.root.winfo_width(),self.small)
        self.inspect()
        self.state.set("输入新描述，或在下方挑选场景。")

    def save_project(self):
        if self.live:
            self.save_view()
            self.state.set("已保存到「我的项目」，下次可直接打开。")
        else:
            self.state.set("请先打开实时预览，场景和描述会一起保存。")

    def say(self,text,role="codex"):
        self.transcript.config(state="normal")
        self.transcript.insert("end",("Codex   " if role=="codex" else "")+text+"\n",role)
        self.transcript.config(state="disabled")
        self.transcript.see("end")

    def task(self,status,work,callback):
        if self.busy or self.worker:
            self.state.set("请等待当前操作完成。")
            return
        self.busy=True
        self.send.active(False)
        self.state.set(status)
        future=self.executor.submit(work)
        def done():
            if not future.done():
                self.root.after(120,done)
                return
            self.busy=False
            self.send.active(True)
            try:
                result=future.result()
                callback(result)
            except Exception as exc:
                self.state.set("操作未完成。"+str(exc)[:95])
        self.root.after(120,done)

    def send_edit(self):
        request=self.command.get("1.0","end").strip()
        if not request or not self.live or self.busy:
            return "break"
        project=self.job
        name=self.selected
        target=self.label_for(name) if name else ""
        opt=copy.deepcopy(self.xform["look"])
        self.say(request,"user")
        def apply(cmd):
            if self.job!=project or not self.live:
                return
            edited=changes.revised(self.xform,cmd,name)
            if cmd["move"]=="delete" and not messagebox.askyesno("移除物体","从当前场景移除 "+target+"？",parent=self.root):
                return
            self.mark()
            self.xform=edited
            if cmd["move"]=="delete":
                self.selected=None
            if self.command.get("1.0","end").strip()==request:
                self.command.delete("1.0","end")
            self.sync_edit()
            labels=dict(weather="天气",time="时间",style="风格",move="位置",finish="材质",brightness="亮度",
                        zoom="远近",height="机位",wind="风力",fog="雾气",density="植被",size="大小",
                        focus="景深",blur="动感",rays="光束")
            self.say("已更新"+"、".join(labels[k] for k,v in cmd.items() if v!="keep")+"。可按 Ctrl+Z 撤销。")
            self.state.set("修改已应用到当前项目，其他设置已保留。")
        self.task("Codex 正在理解修改要求…",lambda:changes.describe(request,target,opt),apply)
        return "break"

    def quality_mode(self):
        self.hd=not self.hd
        self.hd_btn.title="自动高清" if self.hd else "实时流畅"
        self.hd_btn.paint()
        self.draw_live(self.hd and not self.playing)

    def proof_quality(self,event):
        if not self.live or self.busy:
            return
        menu=tk.Menu(self.root,tearoff=0)
        for key,title in library.LEVELS.items():
            menu.add_command(label=title,command=lambda k=key:self.proof(k))
        menu.tk_popup(event.x_root,event.y_root)

    def proof(self,quality=None):
        if not self.live or self.busy:
            return
        if self.playing:
            self.toggle()
        self.camera_view()
        edits=copy.deepcopy(self.xform)
        frame,project,exe,level=self.idx,self.job,self.tool.get(),quality or self.quality.get()
        def show(path):
            win=tk.Toplevel(self.root,bg=BG)
            win.title(f"成片预览 · 第 {frame+1} 帧 · {library.LEVELS[level]}")
            win.image=photo(path,self.root.winfo_screenwidth()-110,self.root.winfo_screenheight()-150)
            tk.Label(win,image=win.image,bg=BG).pack()
            win.bind("<Escape>",lambda e:win.destroy())
            self.state.set("已用 Blender 渲染所选的一帧。没有提交视频任务。")
        self.task("正在用 Blender 渲染当前一帧…",lambda:proof_frame(project,exe,edits,frame,level),show)

    def label_for(self,key):
        return self.xform["objects"].get(key,{}).get("name",name_of(key))

    def list_objects(self):
        self.objectlist.delete(0,"end")
        self.keys=[]
        if not self.live:
            self.objectlist.insert("end","  打开预览后选择物体")
            return
        records=self.xform["objects"]
        keys=dict.fromkeys([*reversed(records),*self.live.ids])
        self.keys=[k for k in keys if k and not records.get(k,{}).get("hidden")
                   and not k.startswith(changes.PRECIP) and (not k.startswith("@") or k in records)]
        if self.keys:
            self.objectlist.insert("end",*["  "+self.label_for(key) for key in self.keys])
        if self.selected in self.keys:
            idx=self.keys.index(self.selected)
            self.objectlist.selection_set(idx)
            self.objectlist.see(idx)

    def choose_object(self,*_):
        sel=self.objectlist.curselection()
        if self.live and sel and sel[0]<len(self.keys):
            self.selected=self.keys[sel[0]]
            self.live.selected=self.selected
            self.redraw()

    def coords(self,x,y):
        w,h=self.image.width(),self.image.height()
        return ((x-self.picture.winfo_width()/2)/w+.5,(y-self.picture.winfo_height()/2)/h+.5)

    def select_hit(self,event):
        if not self.live:
            self.expand()
            return
        if self.playing:
            self.toggle()
        u,v=self.coords(event.x,event.y)
        if not 0<=u<=1 or not 0<=v<=1:
            return
        self.draw_live()
        name,depth,point=self.live.pick(u,v)
        self.selected=self.live.selected=name or None
        self.list_objects()
        self.grab=None
        if name:
            import numpy as np
            self.xform["distance"]=float(np.linalg.norm(point-self.live.eye[:3,3]))
            initial=self.xform["objects"].get(name,{}).get("offset",[0,0,0])
            self.grab=(point,depth,np.array(initial),False)
            self.state.set("已选中 "+self.label_for(name)+"。可拖动、滚轮缩放或右键替换。")
        else:
            self.press(event)
        self.redraw()

    def move_hit(self,event):
        if not self.live:
            return
        if not self.selected:
            self.pan(event)
            return
        if not getattr(self,"grab",None):
            return
        point,depth,initial,moved=self.grab
        if not moved:
            self.mark()
            self.grab=(point,depth,initial,True)
        new=self.live.unproject(*self.coords(event.x,event.y),depth)
        delta=new-point
        parent=self.live.rows.get(self.selected)
        if parent:
            import numpy as np
            delta=np.linalg.solve(self.live.latest[parent][:3,:3],delta)
        self.xform["objects"].setdefault(self.selected,{})["offset"]=(initial+delta).tolist()
        self.redraw()

    def release_hit(self,*_):
        self.grab=None

    def size_hit(self,event):
        if self.live and self.selected:
            self.alter("scale",1.09 if event.delta>0 else 1/1.09)
        else:
            self.wheel(event)

    def alter(self,key,value):
        if not self.live or not self.selected:
            self.state.set("先在画面里点选一个物体。")
            return
        self.mark((self.selected,key) if key!="finish" else None)
        obj=self.xform["objects"].setdefault(self.selected,{})
        if key=="finish":
            obj.pop("texture",None)
        if key=="angle":
            value=(obj.get(key,0)+value)%360
        if key=="scale":
            value=max(.04,min(25,obj.get(key,1)*value))
        obj[key]=value
        self.redraw()

    def remove_object(self):
        if self.live and self.selected:
            self.alter("hidden",True)
            self.selected=self.live.selected=None
            self.list_objects()
            self.state.set("已从场景移除，Ctrl+Z 可撤销。素材库原文件仍保留。")

    def finish_menu(self):
        if not self.selected:
            self.state.set("请先选择物体。")
            return
        menu=tk.Menu(self.root,tearoff=0)
        for k,t in changes.FINISH.items():
            menu.add_command(label=t,command=lambda key=k:self.alter("finish",key))
        menu.tk_popup(*self.root.winfo_pointerxy())

    def context_menu(self,event):
        if not self.live:
            return
        if event.widget is self.picture:
            self.select_hit(event)
        else:
            self.objectlist.selection_clear(0,"end")
            self.objectlist.selection_set(self.objectlist.nearest(event.y))
            self.choose_object()
        menu=tk.Menu(self.root,tearoff=0)
        if self.selected:
            menu.add_command(label="换材质",command=self.finish_menu)
            menu.add_command(label="旋转 15°",command=lambda:self.alter("angle",15))
            menu.add_command(label="替换模型…",command=self.replace_menu)
            menu.add_command(label="删除物体",command=self.remove_object)
        menu.add_command(label="回到拍摄视角",command=self.camera_view)
        menu.add_command(label="撤销",command=self.undo)
        menu.tk_popup(event.x_root,event.y_root)

    def replace_menu(self):
        menu=tk.Menu(self.root,tearoff=0)
        for a in library.items():
            if a.kind=="模型":
                menu.add_command(label=a.name,command=lambda asset=a:self.attach_asset(asset,replace=True))
        menu.add_command(label="导入模型…",command=self.import_asset)
        menu.tk_popup(*self.root.winfo_pointerxy())

    def orbit_start(self,event):
        if self.live:
            if self.playing:
                self.toggle()
            self.grab=None
            self.start_orbit=(event.x,event.y,*self.live.orbit)
            if self.live.pivot is None:
                self.live.pivot=self.live.pick(.5,.5)[2]

    def orbit_move(self,event):
        if self.live and self.live.pivot is not None and hasattr(self,"start_orbit"):
            x,y,a,b=self.start_orbit
            self.live.orbit=[a+(x-event.x)*.008,max(-1.45,min(1.45,b+(y-event.y)*.008))]
            self.live.shadow_tick=None
            self.context.config(text="环视仅供观察")
            self.redraw()

    def camera_view(self):
        if self.live:
            self.live.orbit=[0,0]
            self.live.pivot=None
            self.live.shadow_tick=None
            self.context.config(text="按住 Shift 拖动环视")
            self.redraw()

    def star_asset(self,a):
        if a:
            library.favorite(a.folder.name)
            self.shelf.stars=library.stars()
            self.shelf.draw()
            self.state.set("已收藏 "+a.name if a.folder.name in self.shelf.stars else "已取消收藏")

    def asset_menu(self,e,a):
        menu=tk.Menu(self.root,tearoff=0)
        if a.kind=="模型":
            menu.add_command(label="旋转查看",command=lambda:self.spin_asset(a))
            if self.selected and self.live:
                menu.add_command(label="替换选中物体",command=lambda:self.attach_asset(a,replace=True))
        menu.add_command(label="收藏 / 取消收藏",command=lambda:self.star_asset(a))
        menu.add_command(label="打开文件夹",command=lambda:self.open_path(a.folder))
        menu.tk_popup(e.x_root,e.y_root)

    def import_asset(self):
        if self.busy or not self.ready():
            return
        files=filedialog.askopenfilenames(title="导入可信的静态模型（保留配套贴图）",parent=self.root,
                           filetypes=[("3D"," ".join("*"+s for s in resources.FORMATS))])
        if not files:
            return
        exe=self.tool.get()
        def ingest():
            count=0
            failed=[]
            for path in files:
                try:
                    count+=int(resources.import_local(exe,path)[1])
                except Exception as exc:
                    failed.append(Path(path).name+" · "+str(exc))
            return count,failed
        def done(result):
            count,failed=result
            self.shelf.query.set("")
            self.shelf.refresh("全部素材")
            self.dock.grid()
            message=f"已导入 {count} 个，跳过重复 {len(files)-count-len(failed)} 个。"
            if self.browser:
                self.browser.reload()
                self.browser.status.config(text=message)
            self.state.set(message)
            if failed:
                messagebox.showwarning("部分导入失败","\n".join(failed[:6]),parent=self.root)
        self.task("本地转换模型并检查重复文件…",ingest,done)

    def missing_asset(self):
        win=self.window("需要素材",448,178)
        self.label(win,"暂时找不到合适的模型",17,WHITE,True).pack(anchor="w",padx=18,pady=(18,6))
        self.label(win,"可以选择本地文件，或让 Codex 建模后从素材栏使用。",13).pack(anchor="w",padx=18)
        bar=tk.Frame(win,bg=PANEL)
        bar.pack(side="bottom",pady=16)
        def choose(fn):
            win.destroy()
            fn()
        Button(bar,"导入模型",lambda:choose(self.import_asset),124,38,"primary").pack(side="left")
        Button(bar,"打开素材库",lambda:choose(lambda:self.collection(True)),124,38).pack(side="left",padx=8)
        Button(bar,"返回",win.destroy,74,38).pack(side="left")

    def spin_asset(self,asset):
        if not asset or asset.kind!="模型" or self.busy or not self.ready():
            return
        exe=self.tool.get()
        if self.playing:
            self.toggle()
        def show(root):
            import numpy as np
            from PIL import ImageTk,Image
            from viewer import View
            view=View(root/"mesh","studio","sun",self.live.ctx if self.live else None)
            view.pivot=np.zeros(3)
            view.pivot[2]=.45
            window=self.window(asset.name+" · 拖动旋转",456,478)
            window.grab_set()
            img=tk.Label(window,bg=BG,cursor="fleur")
            img.pack(fill="both",expand=True)
            self.label(window,"拖动旋转  ·  滚轮缩放  ·  Esc 返回",14).pack(pady=10)
            settings=dict(dispatch.DEFAULT)
            def paint():
                im=view.draw(0,settings)
                im.thumbnail((px(445),px(425)),Image.Resampling.LANCZOS)
                img.pic=ImageTk.PhotoImage(im)
                img.config(image=img.pic)
            def press(e):
                img.anchor=e.x,e.y,*view.orbit
            def rotate(e):
                x,y,a,b=img.anchor
                view.orbit=[a+(x-e.x)*.01,b+(y-e.y)*.01]
                paint()
            def zoom(e):
                settings["zoom"]=max(.4,min(4,settings["zoom"]*(1.1 if e.delta>0 else 1/1.1)))
                paint()
            img.bind("<Button-1>",press)
            img.bind("<B1-Motion>",rotate)
            img.bind("<MouseWheel>",zoom)
            window.bind("<Destroy>",lambda e:view.close() if e.widget==window else None)
            paint()
            if (root/"thumbnail.png").exists():
                self.shelf.pictures[asset.folder.name]=root/"thumbnail.png"
                self.shelf.draw()
            self.state.set("已打开三维查看。")
        self.task("正在读取模型…",lambda:resources.model_cache(exe,asset),show)

    def attach_asset(self,a,uv=None,replace=False):
        if not self.live or self.busy or not self.ready():
            return
        if self.playing:
            self.toggle()
        self.draw_live()
        job,exe=self.job,self.tool.get()
        name,depth,point=self.live.pick(*(uv or (.5,.55)))
        target=name if uv else self.selected
        if (replace or a.kind=="贴图") and not target:
            self.state.set("先在画面中选择物体，或把素材拖到物体上。")
            return
        if replace:
            point=self.live.origin(target)
        def added(key):
            if not self.live or job!=self.job:
                return
            self.mark()
            objects=self.xform["objects"]
            if a.kind=="模型":
                if replace:
                    objects.setdefault(target,{})["hidden"]=True
                uid="@"+uuid.uuid4().hex
                objects[uid]=dict(model=key,name=a.name,offset=point.tolist(),scale=1.)
                self.selected=uid
            elif a.kind=="贴图":
                objects.setdefault(target,{})["texture"]=key
                self.selected=target
            else:
                self.xform["sky"]=key
            self.sync_edit()
            self.state.set("已应用 "+a.name+"。环境光、完整材质请看成片单帧。")
        self.task("正在把素材保存到项目…",lambda:resources.attach(exe,job,a),added)
