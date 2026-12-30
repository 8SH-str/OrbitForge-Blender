"""OrbitForge's small, keyboard-accessible Tk drawing controls."""
import tkinter as tk
from tkinter import font as tkfont
import math

BG, PANEL, BOX, EDGE = "#101317", "#181d23", "#222931", "#313a44"
WHITE, MUTED, MINT, INK = "#f1f5f7", "#a4b1bf", "#71e5be", "#092b25"
FONT = "Microsoft YaHei UI"
SCALE = 1.


def native_dpi():
    """Opt into native Windows pixels before Tk creates any windows."""
    import sys
    if sys.platform=="win32":
        import ctypes
        global SCALE
        user=ctypes.windll.user32
        user.SetProcessDPIAware()
        if hasattr(user,"GetDpiForSystem"):
            SCALE=max(1.,min(user.GetDpiForSystem()/96,2.,(user.GetSystemMetrics(1)-88)/650,
                             (user.GetSystemMetrics(0)-36)/910))


def px(value):
    return round(value*SCALE)


def font(size=14, bold=False):
    return FONT, -px(size), "bold" if bold else "normal"


def rect(c,x,y,x2,y2,r,fill,edge=None,width=1):
    r=min(r,(x2-x)/2,(y2-y)/2)
    return c.create_polygon(x+r,y,x2-r,y,x2,y,x2,y+r,x2,y2-r,x2,y2,x2-r,y2,
                            x+r,y2,x,y2,x,y2-r,x,y+r,x,y, smooth=True,splinesteps=18,
                            fill=fill,outline=edge or fill,width=width)


def icon(c,name,x,y,color):
    def stroke(*pts):
        c.create_line(*[p+(x if i%2==0 else y) for i,p in enumerate(pts)],
                      fill=color,width=1.7,joinstyle="round",capstyle="round")
    def circle(cx,cy,r):
        c.create_oval(x+cx-r,y+cy-r,x+cx+r,y+cy+r,outline=color,width=1.6)
    if name=="folder":
        stroke(-9,-6,-3,-6,0,-3,9,-3,9,6,-9,6,-9,-6)
        stroke(-9,0,9,0)
    elif name=="tune":
        for dy,k in ((-5,-3),(0,4),(5,-1)):
            stroke(-8,dy,k-2,dy)
            stroke(k+2,dy,8,dy)
            circle(k,dy,2)
    elif name=="settings":
        circle(0,0,6)
        circle(0,0,2)
        for i in range(8):
            a=i*math.pi/4
            stroke(6*math.cos(a),6*math.sin(a),8*math.cos(a),8*math.sin(a))
    elif name=="resume":
        c.create_arc(x-7,y-7,x+7,y+7,start=-120,extent=268,style="arc",outline=color,width=1.6)
        stroke(-8,-8,-7,-2,-2,-3)
        stroke(0,-4,0,0,3,2)
    elif name=="monitor":
        rect(c,x-9,y-7,x+9,y+4,2,"",color,1.6)
        stroke(0,4,0,7)
        stroke(-4,7,4,7)
    elif name=="phone":
        rect(c,x-5,y-9,x+5,y+9,2,"",color,1.6)
        stroke(-1,6,1,6)
    elif name=="play":
        c.create_polygon(x-5,y-7,x+7,y,x-5,y+7,fill=color)
    elif name=="expand":
        for a,b in [(-1,1),(1,-1)]:
            stroke(2*a,7*b,7*a,7*b,7*a,2*b)
            stroke(a,b,7*a,7*b)
    elif name=="stop":
        rect(c,x-6,y-6,x+6,y+6,2,color)
    elif name=="check":
        stroke(-5,0,-1,4,6,-4)
    elif name=="arrow":
        stroke(-7,0,7,0,2,-5)
        stroke(7,0,2,5)


class Button(tk.Canvas):
    def __init__(self,parent,title,cmd,width=96,height=36,kind="normal",symbol="",size=14):
        super().__init__(parent,bg=parent["bg"],width=px(width),height=px(height),
                         bd=0,highlightthickness=0,takefocus=1,cursor="hand2")
        self.title,self.cmd,self.kind,self.symbol=title,cmd,kind,symbol
        self.size=size
        self.hover=self.focused=self.selected=False
        self.bind("<Configure>",self.paint)
        for event,attr,val in [("Enter","hover",True),("Leave","hover",False),
                               ("FocusIn","focused",True),("FocusOut","focused",False)]:
            self.bind("<"+event+">",lambda e,a=attr,v=val:self.flag(a,v))
        self.bind("<ButtonRelease-1>",lambda e:self.invoke() if 0<=e.x<self.winfo_width()
                  and 0<=e.y<self.winfo_height() else None)
        for key in ("<Return>","<space>"):
            self.bind(key,lambda e:self.invoke())

    def invoke(self):
        if self["state"]!="disabled":
            self.cmd()

    def flag(self,attr,value):
        setattr(self,attr,value)
        self.paint()

    def active(self,enabled):
        self.configure(state="normal" if enabled else "disabled",takefocus=int(enabled),
                       cursor="hand2" if enabled else "")
        self.hover=False
        self.paint()

    def paint(self,*args):
        self.delete("all")
        w,h=self.winfo_width(),self.winfo_height()
        if w<5:
            return
        primary=self.kind=="primary"
        fill,fg,edge=("#323d48" if self.hover else BOX),WHITE,None
        if self.kind=="ghost":
            fill=BOX if self.hover else self["bg"]
            fg=WHITE if self.hover else MUTED
        if self.kind=="option":
            fill="#22443d" if self.selected else ("#29333c" if self.hover else BOX)
            fg=MINT if self.selected else WHITE
            edge=MINT if self.selected else EDGE
        if primary:
            fill,fg=("#98f4d5" if self.hover else MINT),INK
        if self["state"]=="disabled":
            fill,fg=BOX,"#83909d"
        rect(self,1,1,w-1,h-1,9,fill,MINT if self.focused else edge)
        ft=font(self.size,primary or self.selected)
        tw=tkfont.Font(font=ft).measure(self.title)
        if self.symbol:
            icon(self,self.symbol,(w-tw)/2-5 if self.title else w/2,h/2,fg)
        self.create_text(w/2+(13 if self.symbol else 0),h/2,
                         text=self.title,fill=fg,font=ft)


class Toggle(Button):
    def __init__(self,parent,var):
        self.var=var
        super().__init__(parent,"",lambda:var.set(not var.get()),48,28)
        var.trace_add("write",self.paint)

    def paint(self,*args):
        self.delete("all")
        on=self.var.get()
        rect(self,2,3,46,25,11,MINT if on else "#4a5662",WHITE if self.focused else None)
        x=34 if on else 14
        self.create_oval(x-8,6,x+8,22,fill=MUTED if self["state"]=="disabled" else INK if on else WHITE,outline="")
        self.scale("all",0,0,SCALE,SCALE)


def photo(path,w,h):
    """Fit the whole image; Tk-only installs also work without Pillow."""
    try:
        from PIL import Image,ImageTk,ImageFilter
    except ImportError:
        source=tk.PhotoImage(file=str(path))
        ratio=min(w/source.width(),h/source.height())
        if ratio<.25:
            return source.subsample(math.ceil(1/ratio))
        # Limit temporary pixel buffers for the built-in 768 px covers.
        a,b=max((a/b,a,b) for a in range(1,6) for b in range(1,21)
                if a/b<=ratio)[1:]
        return source if a==b else source.zoom(a).subsample(b)
    with Image.open(path) as im:
        scale=min(w/im.width,h/im.height)
        result=im.resize((max(1,round(im.width*scale)),max(1,round(im.height*scale))),
                         getattr(Image,"Resampling",Image).LANCZOS)
        if scale>1.15 and result.mode in ("RGB","RGBA"):
            result=result.filter(ImageFilter.UnsharpMask(radius=1.2,percent=55,threshold=4))
        return ImageTk.PhotoImage(result)
