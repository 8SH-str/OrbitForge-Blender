"""In-process OpenGL preview of the actual Blender meshes and camera keys."""
import json
import math
from pathlib import Path
import changes
import environment
import moderngl as gl
import numpy as np
from PIL import Image

VERT = """#version 330
uniform mat4 pv, parent, lightPV;
uniform bool baking;
in vec3 point, normal;
in vec2 uv;
in float rut;
in mat4 instance;
in vec3 tag;
uniform float clockWind;
uniform float wind;
flat out int token;
out vec3 position;
out vec3 n;
out vec2 st;
out float mask,dist;
out vec4 shadowCoord;
void main(){
    mat4 model=parent*instance;
    token=int(tag.x);
    if(tag.y>0.){
        float a=tag.y*wind*sin(clockWind+tag.z);
        model=model*mat4(cos(a),0,-sin(a),0,0,1,0,0,sin(a),0,cos(a),0,0,0,0,1);
    }
    vec4 pos=model*vec4(point,1);
    position=pos.xyz;
    shadowCoord=lightPV*pos;
    gl_Position=baking ? shadowCoord : pv*pos;
    mat3 m=mat3(model);
    vec3 scale2=vec3(dot(m[0],m[0]),dot(m[1],m[1]),dot(m[2],m[2]));
    n=normalize(m*(normal/max(scale2,vec3(1e-8))));
    st=uv;
    mask=rut;
    dist=gl_Position.w;
}"""
FRAG = """#version 330
in vec3 n;
in vec2 st;
in float mask,dist;
in vec4 shadowCoord;
flat in int token;
in vec3 position;
uniform int chosen;
uniform vec3 eye;
uniform vec2 surface;
uniform bool picking;
uniform vec3 base,sky,sunColor,lightDir;
uniform bool baking;
uniform sampler2DShadow shadowMap;
uniform float brightness, fog;
uniform int layers;
uniform sampler2D tex0,tex1,envmap;
uniform bool hasSky;
out vec4 pixel;
void main(){
    vec3 tint=base;
    if (layers>0) {
        vec4 texel=texture(tex0,st);
        if(texel.a<.4) discard;
        tint=pow(texel.rgb,vec3(2.2));
        if(layers==2) tint=mix(tint*vec3(.32,.44,.18),pow(texture(tex1,st).rgb,vec3(2.2)),mask);
    }
    if(baking) return;
    if(picking){
        pixel=vec4(float(token&255),float((token>>8)&255),float((token>>16)&255),255.)/255.;
        return;
    }
    vec3 norm=normalize(n);
    float diffuse=max(0.,dot(norm,lightDir));
    vec3 coord=shadowCoord.xyz*.5+.5;
    float edge=max(abs(shadowCoord.x),abs(shadowCoord.y));
    float visibility=1.;
    if(edge<1. && coord.z>0. && coord.z<1.) {
        coord.z-=.00026+.00085*(1.-diffuse);
        vec2 stepUV=vec2(.7)/vec2(textureSize(shadowMap,0));
        float sum=0.;
        for(int i=-1;i<=1;i++)
            for(int j=-1;j<=1;j++)
                sum+=texture(shadowMap,coord+vec3(vec2(i,j)*stepUV,0.));
        visibility=mix(sum/9.,1.,smoothstep(.8,1.,edge));
    }
    vec3 ambient=mix(vec3(.20,.18,.16),vec3(.43,.49,.55),norm.z*.5+.5);
    vec3 color=tint*(ambient+sunColor*diffuse*visibility)*brightness;
    if(hasSky) {
        vec3 r=reflect(normalize(position-eye),norm);
        vec2 sampleUV=vec2(.5-atan(r.y,r.x)/6.2831853,.5-asin(clamp(r.z,-1.,1.))/3.1415926);
        vec3 reflected=textureLod(envmap,sampleUV,surface.x*7.).rgb;
        color+=min(reflected,vec3(6.))*(.13+surface.y*.68)*brightness;
    }
    vec3 halfDir=normalize(normalize(eye-position)+lightDir);
    float spec=pow(max(dot(halfDir,norm),0.),mix(135.,5.,surface.x));
    color+=visibility*sunColor*spec*(.12+.8*surface.y)*(1.-surface.x);
    // Compress highlights gently, keeping contrast in the midtones.
    vec3 shaded=pow(max(color/(1.+color*.42),vec3(0)),vec3(.45455));
    if(fog>0.) {
        shaded=mix(shaded,vec3(dot(shaded,vec3(.21,.72,.07))),.14);
    }
    float haze=1.-exp(-max(0.,dist-1.)*fog);
    pixel=vec4(mix(shaded,sky*pow(brightness,.4),haze),1.);
    if(chosen==token)pixel.rgb=mix(pixel.rgb,vec3(.29,1.,.75),.24);
}"""


class View:
    def __init__(self,root,scene,weather,context=None):
        self.meta=m=json.loads((root/"view.json").read_bytes())
        self.project=root.parent
        self.default_env=root/"environment.hdr"
        self.scene=scene
        self.weather=weather
        self.selected=None
        self.orbit=[0.,0.]
        self.pivot=None
        self.frames=m["frames"]
        self.keys=np.fromfile(root/"keys.bin","f4").reshape(self.frames,1+len(m["parents"]),4,4)
        self.cam=np.array(m["projection"],dtype="f4")
        self.owns=context is None
        self.ctx=c=context or gl.create_standalone_context()
        self.device=c.info["GL_RENDERER"]
        self.program=p=c.program(vertex_shader=VERT,fragment_shader=FRAG)
        self.sky=(.62,.69,.72) if scene in ("ride","forest","gallery") else (.075,.105,.145)
        if weather=="sunset" and scene=="ride":
            self.sky=(.84,.56,.37)
        p["sky"].value=self.sky
        p["fog"].value=(.024 if weather in ("mist","snow","rain") else .006) if scene=="ride" else 0
        p["tex0"].value=0
        p["tex1"].value=1
        p["shadowMap"].value=2
        p["envmap"].value=3
        self.environment=None
        self.backdrop=c.program(vertex_shader="""#version 330
            out vec2 ndc;
            void main(){
              ndc=vec2((gl_VertexID<<1)&2,gl_VertexID&2)*2.-1.;
              gl_Position=vec4(ndc,.999999,1.);
            }""",fragment_shader="""#version 330
            uniform sampler2D skyMap;
            uniform mat4 inversePV;
            uniform vec3 grade;
            in vec2 ndc;
            out vec4 pixel;
            void main(){
              vec4 farP=inversePV*vec4(ndc,1.,1.);
              vec4 nearP=inversePV*vec4(ndc,-1.,1.);
              vec3 d=normalize(farP.xyz/farP.w-nearP.xyz/nearP.w);
              vec2 uv=vec2(.5-atan(d.y,d.x)/6.2831853,.5-asin(clamp(d.z,-1.,1.))/3.1415926);
              vec3 rgb=texture(skyMap,uv).rgb*grade;
              pixel=vec4(pow(rgb/(1.+rgb),vec3(.45455)),1.);
            }""")
        self.backdrop["skyMap"].value=3
        self.quad=c.vertex_array(self.backdrop,[])
        self.span={"studio":4,"car":15}.get(scene,24)
        sunset=weather=="sunset"
        light=np.array([-6,6 if scene=="ride" else -6,4 if sunset else 9],dtype="f4")
        light/=np.linalg.norm(light)
        p["lightDir"].value=tuple(light)
        p["sunColor"].value=(1.25,.65,.32) if sunset else (1.02,.92,.79)
        right=np.cross([0,0,1],light)
        right/=np.linalg.norm(right)
        self.light_axes=np.array([right,np.cross(light,right),-light/3],dtype="f4")/self.span
        self.shadow=c.depth_texture((2048,2048))
        self.shadow.compare_func="<="
        self.shadow.repeat_x=self.shadow.repeat_y=False
        self.shadow.filter=(gl.LINEAR,gl.LINEAR)
        self.shadow_target=c.framebuffer(depth_attachment=self.shadow)
        self.dummy=c.depth_texture((1,1))
        self.shadow_tick=None
        aspect=m["width"]/m["height"]
        def dims(long_edge):
            return (long_edge,round(long_edge/aspect)) if aspect>=1 else (round(long_edge*aspect),long_edge)
        self.fast=c.simple_framebuffer(dims(1280),components=4)
        self.fine=c.simple_framebuffer(dims(1920),components=4)
        self.msaa=None
        if c.max_samples>=4:
            try:
                self.msaa=c.simple_framebuffer(self.fine.size,components=4,samples=4)
            except gl.Error:
                pass
        self.identity=np.eye(4,dtype="f4")
        self.hit=c.simple_framebuffer(dims(1024),components=4)
        self.items=[]
        self.sources=[]
        self.ids={}
        self.names={}
        self.textures={}
        self.loaded=set()
        self.cached=None
        self.read_mesh(root,m)
        self.rows={name:idx for _,_,idx,_,_,_,names,_ in self.sources for name in names}

    def texture(self,path):
        if path not in self.textures:
            with Image.open(path) as im:
                img=im.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                img.thumbnail((2048,2048),Image.Resampling.LANCZOS)
                tex=self.ctx.texture(img.size,4,img.tobytes())
                tex.build_mipmaps()
                if self.ctx.max_anisotropy>1:
                    tex.anisotropy=min(8,self.ctx.max_anisotropy)
                self.textures[path]=tex
        return self.textures[path]

    def read_mesh(self,root,m,uid=None):
        with (root/"scene.bin").open("rb") as f:
            for i,(nv,ni,owner,color,names) in enumerate(m["parts"]):
                vertices=self.ctx.buffer(f.read(36*nv))
                transforms=np.frombuffer(f.read(64*ni),dtype="f4").reshape(-1,4,4).transpose(0,2,1)
                tex=[]
                for name in names:
                    path=(root/name).resolve()
                    if path.parent!=root.resolve():
                        raise ValueError("Invalid texture")
                    tex.append(self.texture(path))
                idx=m["parents"].index(owner)+1 if owner else None
                slots=[uid]*ni if uid else m["slots"][i] if "slots" in m else [""]*ni
                finish=m["finishes"][i] if "finishes" in m else [.55,0]
                self.sources.append((vertices,transforms,idx,color,tex,finish,slots,uid))
                for name in slots:
                    number=self.ids.setdefault(name,len(self.ids)+1)
                    self.names[number]=name

    def update_scene(self,edits):
        opt=edits.get("look",changes.look(self.weather))
        objects=edits.get("objects",{})
        token=json.dumps([opt,objects,edits.get("sky")])
        if token==self.cached:
            return
        for uid,state in objects.items():
            if state.get("model") and uid not in self.loaded and not state.get("hidden"):
                path=changes.resource(self.project,state["model"])/"mesh"
                self.read_mesh(path,json.loads((path/"view.json").read_bytes()),uid)
                self.loaded.add(uid)
        for vao,_,_,_,_,_,poses in self.items:
            vao.release()
            poses.release()
        self.items.clear()
        self.shadow_tick=None
        self.origins={}
        for vertices,transforms,idx,color,tex,finish,slots,uid in self.sources:
            if uid and uid not in objects:
                continue
            groups={}
            for name,original in zip(slots,transforms):
                state=objects.get(name,{})
                if state.get("hidden") or not changes.visible(name,opt) or name.startswith(changes.PRECIP):
                    continue
                group=groups.setdefault((state.get("finish","base"),state.get("texture")),[])
                mat=original.copy()
                if state:
                    a=math.radians(state.get("angle",0))
                    c,s=math.cos(a),math.sin(a)
                    mat[:3,:3]=mat[:3,:3]@np.array([[c,-s,0],[s,c,0],[0,0,1]])*state.get("scale",1.)
                    mat[:3,3]+=state.get("offset",[0,0,0])
                tag=[self.ids[name],changes.wind_amount(name) if name.startswith(changes.PLANTS) else 0,changes.wind_phase(name)]
                self.origins[name]=(mat[:3,3].copy(),idx)
                group.append([*mat.T.ravel(),*tag])
                extra=changes.extra_plant(name,opt)
                if extra and not name.startswith("Canopy"):
                    mat[:2,3]+=extra[:2]
                    mat[:3,:3]*=extra[2]
                    group.append([*mat.T.ravel(),*tag])
            for (style,key),data in groups.items():
                poses=self.ctx.buffer(np.asarray(data,dtype="f4"))
                vao=self.ctx.vertex_array(self.program,[(vertices,"3f 3f 2f 1f","point","normal","uv","rut"),
                                               (poses,"16f 3f /i","instance","tag")])
                surface,tint,layers=finish,color,tex
                if key:
                    layers=[self.texture(next(changes.resource(self.project,key).glob("Diffuse*.jpg")))]
                elif style in changes.SURFACES:
                    rough,metal,tint=changes.SURFACES[style]
                    surface,layers=(rough,metal),[]
                self.items.append((vao,len(data),idx,tint,layers,surface,poses))
        self.cached=token
        self.options=opt
        env=changes.resource(self.project,edits["sky"])/"sky.hdr" if edits.get("sky") else self.default_env
        if getattr(self,"sky_path",None)!=env:
            if self.environment:
                self.environment.release()
                self.environment=None
            if env and env.is_file():
                try:
                    rgb=environment.read(env)
                    self.environment=self.ctx.texture((rgb.shape[1],rgb.shape[0]),3,rgb.tobytes(),dtype="f4")
                    self.environment.repeat_y=False
                    self.environment.build_mipmaps()
                except (ValueError,OSError):
                    pass
            self.sky_path=env
        self.sky=(.63,.72,.8) if self.scene in ("ride","gallery","forest") else (.075,.105,.145)
        self.sky=tuple(a*b for a,b in zip(self.sky,changes.palette(opt)))
        p=self.program
        p["sky"].value=self.sky
        fog={"mist":.029,"rain":.021,"snow":.033}.get(opt["weather"],.004)
        p["fog"].value=fog*opt["fog"]
        p["wind"].value=opt["wind"]
        angle=math.radians(opt["sun"])
        x,y=-6,6 if self.scene=="ride" else -6
        light=np.array([x*math.cos(angle)-y*math.sin(angle),x*math.sin(angle)+y*math.cos(angle),
                        4 if opt["time"] in ("dusk","morning") else 9])
        light/=np.linalg.norm(light)
        p["lightDir"].value=tuple(light)
        p["sunColor"].value=changes.palette(opt)
        right=np.cross([0,0,1],light)
        right/=np.linalg.norm(right)
        self.light_axes=np.array([right,np.cross(light,right),-light/3],dtype="f4")/self.span

    def unproject(self,u,v,depth):
        point=self.inverse@np.array([2*u-1,1-2*v,depth*2-1,1])
        return point[:3]/point[3]

    def origin(self,key):
        point,idx=self.origins[key]
        return (self.latest[idx]@np.append(point,1))[:3] if idx else point

    def pick(self,u,v):
        self.hit.use()
        self.hit.clear(0,0,0,0)
        self.program["picking"].value=True
        self.geometry(self.latest)
        self.program["picking"].value=False
        w,h=self.hit.size
        region=(min(w-1,max(0,int(u*w))),min(h-1,max(0,int((1-v)*h))),1,1)
        key=int.from_bytes(self.hit.read(viewport=region,components=3,alignment=1),"little")
        depth=float(np.frombuffer(self.hit.read(viewport=region,attachment=-1,components=1,dtype="f4"),"f4")[0])
        if depth>=.999999:
            front=self.eye[:3,3]-self.eye[:3,2]*self.span*.45
            clip=self.pv@np.append(front,1)
            depth=clip[2]/clip[3]*.5+.5
        return self.names.get(key),depth,self.unproject(u,v,depth)

    def draw(self,tick,edits,fine=False):
        self.update_scene(edits)
        keys=self.keys[tick%self.frames]
        self.latest=keys
        camera=np.linalg.inv(keys[0])
        camera[2,3]+=edits.get("lift",0.)
        if self.pivot is not None:
            yaw,pitch=self.orbit
            c,s=math.cos(yaw),math.sin(yaw)
            rz=np.array([[c,-s,0],[s,c,0],[0,0,1]])
            c,s=math.cos(pitch),math.sin(pitch)
            rx=np.array([[1,0,0],[0,c,-s],[0,s,c]])
            rot=rz@camera[:3,:3]@rx@camera[:3,:3].T
            camera[:3,:3]=rot@camera[:3,:3]
            camera[:3,3]=self.pivot+rot@(camera[:3,3]-self.pivot)
        self.eye=camera
        self.ctx.enable_only(gl.DEPTH_TEST)
        p=self.program
        p["chosen"].value=self.ids.get(self.selected,0)
        p["clockWind"].value=(tick+1)*.097
        p["eye"].value=tuple(camera[:3,3])
        if self.shadow_tick!=tick:
            center=camera[:3,3]-camera[:3,2]*self.span*.55
            light=self.identity.copy()
            light[:3,:3]=self.light_axes
            light[:3,3]=-self.light_axes@center
            # Snap the shadow projection to whole texels during camera motion.
            light[:2,3]=np.round(light[:2,3]*1024)/1024
            p["lightPV"].write(light.T.copy())
            p["baking"].value=True
            self.dummy.use(2)
            self.shadow_target.use()
            self.shadow_target.clear(depth=1.)
            self.geometry(keys)
            self.shadow_tick=tick
        p["baking"].value=False
        self.shadow.use(2)
        output=self.fine if fine else self.fast
        target=self.msaa if fine and self.msaa is not None else output
        target.use()
        exposure=2**(edits["ev"]+self.meta["ev"])
        target.clear(*(v*exposure**.4 for v in self.sky),1)
        proj=self.cam.copy()
        proj[0,0]*=edits["zoom"]
        proj[1,1]*=edits["zoom"]
        proj[0]+=proj[3]*edits["x"]*2
        proj[1]+=proj[3]*edits["y"]*2
        self.pv=proj@np.linalg.inv(camera)
        self.inverse=np.linalg.inv(self.pv)
        p["pv"].write(self.pv.T.copy())
        p["brightness"].value=exposure
        p["hasSky"].value=self.environment is not None
        if self.environment:
            self.environment.use(3)
            self.backdrop["inversePV"].write(self.inverse.T.copy())
            self.backdrop["grade"].value=tuple(x*exposure for x in changes.palette(self.options))
            self.quad.render(vertices=3)
        self.geometry(keys)
        if target is not output:
            self.ctx.copy_framebuffer(output,target)
        image=Image.frombytes("RGB",output.size,output.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        if self.options["weather"] in ("rain","snow"):
            from PIL import ImageDraw
            draw=ImageDraw.Draw(image,"RGBA")
            snow=self.options["weather"]=="snow"
            w,h=output.size
            for i in range(520):
                x=(i*7919%1069)/1069*w
                y=((i*4177%1153)/1153+tick*(.009 if snow else .05)*(1+i%7*.1))%1*h
                if snow:
                    draw.ellipse((x,y,x+3,y+3),fill=(240,248,255,165))
                else:
                    draw.line((x,y,x-2,y+15),fill=(211,230,250,80))
        return image

    def geometry(self,keys):
        p=self.program
        for vao,ni,idx,color,tex,surface,_ in self.items:
            p["surface"].value=tuple(surface)
            p["parent"].write(self.identity if idx is None else keys[idx].T.copy())
            p["layers"].value=len(tex)
            p["base"].value=tuple(color)
            for i,texture in enumerate(tex):
                texture.use(i)
            vao.render(instances=ni)

    def close(self):
        self.items.clear()
        self.sources.clear()
        self.textures.clear()
        if self.owns:
            self.ctx.release()
