"""In-process OpenGL preview of the actual Blender meshes and camera keys."""
import json
import moderngl as gl
import numpy as np
from PIL import Image

VERT = """#version 330
uniform mat4 pv, parent;
in vec3 point, normal;
in vec2 uv;
in float rut;
in mat4 instance;
out vec3 n;
out vec2 st;
out float mask,dist;
void main(){
    mat4 model=parent*instance;
    gl_Position=pv*model*vec4(point,1);
    n=normalize(mat3(model)*normal);
    st=uv;
    mask=rut;
    dist=gl_Position.w;
}"""
FRAG = """#version 330
in vec3 n;
in vec2 st;
in float mask,dist;
uniform vec3 base,sky;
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
    vec3 norm=normalize(n);
    float sun=.32+.65*max(0.,dot(norm,normalize(vec3(-.42,-.55,.8))))+.16*abs(norm.z);
    vec3 shaded=pow(max(tint*sun,vec3(0)),vec3(.45455));
    if(fog>0.) {
        shaded=mix(shaded,vec3(dot(shaded,vec3(.21,.72,.07))),.22);
        shaded*=.78+.22*smoothstep(.0,.7,dist);
    }
    pixel=vec4(mix(shaded,sky,clamp(dist*fog,0.,1.))*brightness,1.);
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
        aspect=m["width"]/m["height"]
        self.size=(1280,round(1280/aspect)) if aspect>=1 else (round(1024*aspect),1024)
        self.fbo=c.simple_framebuffer(self.size,components=3)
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
                            img.thumbnail((1024,1024))
                            tex=c.texture(img.size,4,img.tobytes())
                            tex.build_mipmaps()
                            textures[name]=tex
                idx=m["parents"].index(owner)+1 if owner else None
                self.items.append((vao,ni,idx,color,[textures[x] for x in names]))
        self.identity=np.eye(4,dtype="f4")

    def draw(self,tick,edits):
        keys=self.keys[tick%self.frames]
        self.fbo.use()
        self.ctx.enable_only(gl.DEPTH_TEST)
        self.fbo.clear(*self.sky,1)
        p=self.program
        proj=self.cam.copy()
        proj[0,0]*=edits["zoom"]
        proj[1,1]*=edits["zoom"]
        proj[0]+=proj[3]*edits["x"]*2
        proj[1]+=proj[3]*edits["y"]*2
        p["pv"].write((proj@keys[0]).T.copy())
        p["brightness"].value=2**((edits["ev"]+self.meta["ev"])*.45)
        for vao,ni,idx,color,tex in self.items:
            p["parent"].write(self.identity if idx is None else keys[idx].T.copy())
            p["layers"].value=len(tex)
            p["base"].value=tuple(color)
            for i,texture in enumerate(tex):
                texture.use(i)
            vao.render(instances=ni)
        return Image.frombytes("RGB",self.size,self.fbo.read(components=3,alignment=1)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def close(self):
        self.items.clear()
        self.ctx.release()
