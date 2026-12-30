"""In-process OpenGL preview of the actual Blender meshes and camera keys."""
import json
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
out vec3 n;
out vec2 st;
out float mask,dist;
out vec4 shadowCoord;
void main(){
    mat4 model=parent*instance;
    vec4 pos=model*vec4(point,1);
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
uniform vec3 base,sky,sunColor,lightDir;
uniform bool baking;
uniform sampler2DShadow shadowMap;
uniform float brightness, fog;
uniform int layers;
uniform sampler2D tex0,tex1;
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
    // Compress highlights gently, keeping contrast in the midtones.
    vec3 shaded=pow(max(color/(1.+color*.42),vec3(0)),vec3(.45455));
    if(fog>0.) {
        shaded=mix(shaded,vec3(dot(shaded,vec3(.21,.72,.07))),.14);
    }
    float haze=1.-exp(-max(0.,dist-1.)*fog);
    pixel=vec4(mix(shaded,sky*pow(brightness,.4),haze),1.);
}"""


class View:
    def __init__(self,root,scene,weather):
        self.meta=m=json.loads((root/"view.json").read_bytes())
        self.frames=m["frames"]
        self.keys=np.fromfile(root/"keys.bin","f4").reshape(self.frames,1+len(m["parents"]),4,4)
        self.cam=np.array(m["projection"],dtype="f4")
        self.ctx=c=gl.create_standalone_context()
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
        self.items=[]
        textures={}
        with (root/"scene.bin").open("rb") as f:
            for nv,ni,owner,color,names in m["parts"]:
                vertices=c.buffer(f.read(36*nv))
                poses=c.buffer(f.read(64*ni))
                vao=c.vertex_array(p,[(vertices,"3f 3f 2f 1f","point","normal","uv","rut"),
                                      (poses,"16f /i","instance")])
                for name in names:
                    if name not in textures:
                        path=(root/name).resolve()
                        if path.parent!=root.resolve():
                            raise ValueError("Invalid texture")
                        with Image.open(path) as im:
                            img=im.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                            img.thumbnail((2048,2048),Image.Resampling.LANCZOS)
                            tex=c.texture(img.size,4,img.tobytes())
                            tex.build_mipmaps()
                            if c.max_anisotropy>1:
                                tex.anisotropy=min(8,c.max_anisotropy)
                            textures[name]=tex
                idx=m["parents"].index(owner)+1 if owner else None
                self.items.append((vao,ni,idx,color,[textures[x] for x in names]))
        self.identity=np.eye(4,dtype="f4")

    def draw(self,tick,edits,fine=False):
        keys=self.keys[tick%self.frames]
        self.ctx.enable_only(gl.DEPTH_TEST)
        p=self.program
        if self.shadow_tick!=tick:
            camera=np.linalg.inv(keys[0])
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
        p["pv"].write((proj@keys[0]).T.copy())
        p["brightness"].value=exposure
        self.geometry(keys)
        if target is not output:
            self.ctx.copy_framebuffer(output,target)
        return Image.frombytes("RGB",output.size,output.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def geometry(self,keys):
        p=self.program
        for vao,ni,idx,color,tex in self.items:
            p["parent"].write(self.identity if idx is None else keys[idx].T.copy())
            p["layers"].value=len(tex)
            p["base"].value=tuple(color)
            for i,texture in enumerate(tex):
                texture.use(i)
            vao.render(instances=ni)

    def close(self):
        self.items.clear()
        self.ctx.release()
