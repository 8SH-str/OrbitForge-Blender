"""Forest descent in metres, seconds and radians. All motion is baked."""
import math
from math import sin, cos, atan, pi, tau, sqrt
import random
import bpy
from mathutils import Vector
from locations import obj, mesh, tube, paint, line, box, light


_bends=None


def curve(values,t):
    t=max(0,min(4,4*t))
    i=min(3,int(t))
    f=t-i
    return values[i]+(values[i+1]-values[i])*f*f*(3-2*f)


def path(y):
    factor=curve(_bends[0],y/_bends[1]) if _bends else 1.
    return factor*(1.83*sin(.153*y)+.57*sin(.268*y+.4))


def grade(y):
    return -.14*y+.19*sin(.39*y)+.046*sin(1.25*y)+.011*sin(4.3*y)


def height(y,d):
    side = abs(d)
    bank = max(0,side-1.12)
    return (grade(y)+.035*sin(3*d)+.018*cos(d*10+.36*sin(y))+
            min(1,bank)*(.21*sin(y*.6+d)+.12*cos(3.3*d-y*.42))+
            bank*(.22+.15*sin(y*.17+d*.23)-.13*sin(d*.35)))


def trajectory(config):
    fps = config["fps"]
    y = distance = roll = head = bounce = 0
    rates={"fast":10.6,"flow":8.5,"gentle":6.3}
    speeds=[rates[config.get(f"pace_{i}",config["pace"])] for i in range(5)]
    cap=speeds[0]
    speed = cap*.72
    result = []
    for n in range(config["seconds"]*fps):
        cap=curve(speeds,n/(config["seconds"]*fps))
        dx = (path(y+.1)-path(y-.1))*5
        dz = (grade(y+.5)-grade(y-.5))
        curvature = (path(y+.5)+path(y-.5)-2*path(y))*4/(1+dx*dx)**1.5
        target = cap/(1+abs(curvature)*2.2)
        brake = max(0,speed-target)*2.8
        accel = -9.81*dz-.006*speed**2-.22-brake
        roll += (atan(speed**2*curvature/9.81)*.65-roll)*min(1,7/fps)
        surface = height(y,0)
        bounce += ((surface-grade(y+.35)+dz*.35)-bounce)*min(1,12/fps)
        head += (surface-head)*min(1,14/fps)
        result.append((y,distance,speed,roll,head,bounce,brake))
        speed = min(cap,max(4,speed+accel/fps))
        distance += speed/fps
        y += speed/fps/sqrt(1+dx*dx+dz*dz)
    return result


def pbr(name,maps,wet=False,base=None):
    m = base if base else paint("888888")
    m.name = name
    nodes, link = m.node_tree.nodes,m.node_tree.links.new
    bsdf = nodes.new("ShaderNodeBsdfPrincipled") if base else nodes.get("Principled BSDF")
    for kind,key in [("Diffuse","Base Color"),("Rough","Roughness"),("nor_gl","Normal")]:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(maps[kind],check_existing=True)
        if kind!="Diffuse":
            tex.image.colorspace_settings.name="Non-Color"
        socket = tex.outputs[0]
        if kind=="Diffuse" and name=="Undergrowth":
            tint = nodes.new("ShaderNodeMixRGB")
            tint.blend_type = "MULTIPLY"
            tint.inputs[0].default_value = 1
            tint.inputs[2].default_value = (.32,.44,.18,1)
            link(socket,tint.inputs[1])
            socket = tint.outputs[0]
        if kind=="nor_gl":
            normal = nodes.new("ShaderNodeNormalMap")
            normal.inputs[0].default_value = .62
            link(socket,normal.inputs["Color"])
            socket = normal.outputs[0]
        if wet and kind=="Rough":
            scale = nodes.new("ShaderNodeMath")
            scale.operation = "MULTIPLY"
            scale.inputs[1].default_value = .45
            link(socket,scale.inputs[0])
            socket = scale.outputs[0]
        link(socket,bsdf.inputs[key])
    if base:
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "Rut"
        mix = nodes.new("ShaderNodeMixShader")
        link(attr.outputs["Fac"],mix.inputs[0])
        link(nodes.get("Principled BSDF").outputs[0],mix.inputs[1])
        link(bsdf.outputs[0],mix.inputs[2])
        link(mix.outputs[0],nodes.get("Material Output").inputs[0])
    return m


def uvmesh(name,v,f,uv,mat):
    o = mesh(name,v,f,mat,smooth=True)
    data = o.data
    layer = data.uv_layers.new()
    layer.data.foreach_set("uv",[c for loop in data.loops for c in uv[loop.vertex_index]])
    return o


def earth(end,assets,wet,start=0):
    floor = pbr("Undergrowth",assets["floor"])
    pbr("Ruts",assets["track"],wet,floor)
    ds = [-32,-25,-20,-16,-13,-11,-9,-7,-6,-5,-4,-3.5,-3,-2.6,-2.2,-2,-1.8,-1.6]
    ds = ds+[i*.1 for i in range(-14,15)]+[-x for x in reversed(ds)]
    verts,uv,faces,track = [],[],[],[]
    w = len(ds)
    for j in range((end-start+9)*5):
        y = (j+start*5)*.2-8
        for i,d in enumerate(ds):
            verts.append((path(y)+d,y,height(y,d)))
            track.append(max(0,min(1,(1.38-abs(d)+.13*sin(y*1.27+d)+.088*cos(3*y+d*3)+.055*sin(14*y))*2.35)))
            uv.append((d*.34,y*.31))
            if j and i:
                k = j*w+i
                faces.append((k-w-1,k-w,k,k-1))
    o = uvmesh("Singletrack",verts,faces,uv,floor)
    o.data.attributes.new("Rut","FLOAT","POINT").data.foreach_set("value",track)


def load_plants(assets):
    groups = {}
    for role in ["conifer","rocks","fern","grass"]:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=assets[role])
        imported = set(bpy.data.objects)-before
        bpy.context.view_layer.update()
        variants = []
        for o in sorted(imported,key=lambda x:x.name):
            if o.type=="MESH" and ("LOD" not in o.name or "LOD0" in o.name):
                data = o.data
                data.transform(o.matrix_world.to_3x3().to_4x4())
                data.update()
                z = [v.co.z for v in data.vertices]
                variants.append((data,min(z),max(z)-min(z)))
        for o in imported:
            bpy.data.objects.remove(o,do_unlink=True)
        groups[role] = variants
        print(role,[(d.name,round(h,2)) for d,b,h in variants])
    return groups


def woodland(end,assets,rng,start=0,shared=None):
    groups,bark=shared or (load_plants(assets),pbr("Pine",assets["bark"]))
    serial=0
    def plant(role,y,d,h,offset=0):
        nonlocal serial
        data,base,orig = rng.choice(groups[role])
        scale = h/max(.02,orig)
        o = obj(role,data,(path(y)+d,y,height(y,d)-base*scale+offset))
        if shared:
            serial+=1
            o.name=f"{role}.{start}_{serial}"
        o.scale = (scale,scale,scale)
        o.rotation_euler.z = rng.random()*tau
        return o
    # Tall tapered boles share a bark material. Keep crown geometry well above the rider.
    verts,uv,faces = [],[],[]
    for side in (-1,1):
        for i in range(int(end*2.5)):
            y = start+rng.uniform(0 if shared else -6,end)
            d = side*rng.uniform(2.2,21)
            z,x = height(y,d)-.45,path(y)+d
            r = rng.uniform(.105,.405)
            h = rng.uniform(11,21)
            lean = rng.uniform(-.8,.8)
            for j,(up,k) in enumerate([(0,1.6),(.85,1.03),(2,1),(7,.83),(h,.38)]):
                for a in range(13):
                    theta = a*tau/12
                    rr = r*k*(1+.042*sin(theta*5+up))
                    verts.append((x+rr*cos(theta)+up/h*lean,y+rr*sin(theta),z+up))
                    uv.append((a/12,up*.62))
                    n = len(verts)-1
                    if j and a:
                        faces.append((n-14,n-13,n,n-1))
            if i%3==0 and abs(d)<15:
                plant("conifer",y,d,rng.uniform(5,9),rng.uniform(4.6,7))
        for role,count,near,far,low,high,sink in [
                ("conifer",.87,3.8,17,1.7,5.4,.13),
                ("fern",1.7,1.58,5.6,.32,.86,.05),
                ("rocks",.94,1.96,6,.21,.86,.21),
                ("rocks",1.55,1.14,2.25,.023,.126,.013),
                ("grass",3.4,1.36,4.1,.15,.58,.042)]:
            for i in range(int(end*count)):
                plant(role,start+rng.uniform(0 if shared else -4,end),side*rng.uniform(near,far),rng.uniform(low,high),-sink)
    uvmesh(f"Pine grove.{start}" if shared else "Pine grove",verts,faces,uv,bark)
    # Small bunches grow down to the irregular shoulder, with sparse gaps.
    for shade in ("4C692C","8E993E","687B31"):
        blades,polys = [],[]
        for i in range(end*11):
            y = start+rng.uniform(0 if shared else -3,end)
            d = rng.choice((-1,1))*rng.uniform(1.22,3.85)
            for j in range(24):
                a,b = d+rng.uniform(-.13,.13),y+rng.uniform(-.15,.15)
                x,z = path(b)+a,height(b,a)-.042
                h,t = rng.uniform(.14,.42),rng.random()*tau
                dx,dy = h*.6*cos(t),h*.6*sin(t)
                n = len(blades)
                blades.extend([(x-.01,b,z),(x+.01,b,z),(x+dx*.36+.008,b+dy*.36,z+h*.76),
                               (x+dx*.36-.008,b+dy*.36,z+h*.76),(x+dx,b+dy,z+h)])
                polys.extend([(n,n+1,n+2,n+3),(n+3,n+2,n+4)])
        mesh(f"Verge.{start}_{shade}" if shared else "Verge",blades,polys,paint(shade))


def bike():
    black = paint("14191C",.18,.35)
    rubber = paint("1A1B20",0,.78)
    silver = paint("ABB1B8",.87,.19)
    copper = paint("EF7225",.48,.28)
    blue = paint("0A5365",.12,.52)
    root = obj("Fork contact",None,(0,0,0))
    wheel = obj("Wheel rotation",None,(0,.14,.35))
    wheel.parent = root
    front = obj("Suspension",None,(0,0,0))
    front.parent = root
    def part(o,parent=front):
        o.parent = parent
        return o
    for radius,thickness,mat in [(.325,.029,rubber),(.294,.013,black)]:
        part(line([(0,radius*sin(i*tau/80),radius*cos(i*tau/80)) for i in range(81)],thickness,mat),wheel)
    for i in range(52):
        a = tau*i/52
        part(box((0,.352*sin(a),.352*cos(a)),(.046,.019,.009),rubber,.002),wheel).rotation_euler.x=-a
        if i%2==0:
            part(tube((.042*(1 if i%4 else -1),0,0),(0,.29*sin(a),.29*cos(a)),.0015,silver,n=6),wheel)
    part(tube((0,-.92,.392),(0,-.075,.81),.039,copper))
    part(tube((0,-.076,.79),(0,-.056,.973),.027,black))
    part(tube((0,-.07,.96),(0,0,.96),.025,black))
    part(tube((0,0,.91),(0,0,.998),.033,black))
    part(tube((0,0,.997),(0,0,1.002),.012,silver))
    for s in (-1,1):
        def pt(x,y,z):
            return (x*s,y,z)
        part(tube(pt(.065,.14,.35),pt(.065,.046,.69),.026,black),root)
        part(tube(pt(.065,.04,.68),pt(.065,-.026,.85),.019,silver))
        part(tube(pt(.065,-.026,.85),pt(0,-.033,.85),.027,black))
        part(tube(pt(.065,-.026,.85),pt(.065,-.026,.879),.016,copper))
        part(line([pt(0,0,.96),pt(.12,0,.96),pt(.17,-.008,.99),pt(.385,-.044,.99)],.016,black))
        for x in [.045,.205,.227,.37]:
            y = -(x-.17)*.17 if x>.17 else 0
            z = .99 if x>.17 else .96
            part(tube(pt(x,y,z),pt(x+.014,y,z),.021,copper if x==.37 else black))
            part(tube(pt(x+.007,y,z+.016),pt(x+.007,y,z+.022),.004,silver))
        part(tube(pt(.24,-.02,.99),pt(.378,-.043,.99),.022,rubber))
        part(line([pt(.208,-.011,.99),pt(.23,.053,.975),pt(.3,.047,.97),pt(.315,.04,.967)],.006,silver))
        part(line([pt(.21,0,.985),pt(.16,.083,.94),pt(.04,.16,.85),pt(-.06,.13,.76),pt(-.064,.05,.63)],.004,black))
        # Forearm, cuff, palm, thumb and four curled fingers locked to the grip.
        part(tube(pt(.65,-.635,.648),pt(.322,-.088,1.002),.092,blue,.044))
        part(tube(pt(.345,-.129,.977),pt(.321,-.085,1.004),.048,black,.044))
        part(tube(pt(.344,-.125,.98),pt(.34,-.118,.985),.049,copper))
        part(box(pt(.312,-.055,1.015),(.099,.106,.069),rubber,.032))
        part(box(pt(.31,-.06,1.049),(.069,.049,.011),blue,.005))
        for j in range(4):
            x = .273+.024*j
            part(line([pt(x,-.055,1.034),pt(x,-.017,1.028),pt(x,.0,1.009),pt(x,.0,.986),
                       pt(x,-.017,.971)],.012,rubber))
        part(line([pt(.285,-.08,1.012),pt(.259,-.061,.995),pt(.26,-.033,.968)],.016,black))
    return root,front,wheel


def animate(scene,cfg,travel,first=1,last=None):
    root,front,wheel = bike()
    cam = scene.camera = obj("Helmet",bpy.data.cameras.new("Action"),(0,0,0))
    cam.data.lens = 12.8 if cfg["width"]>=cfg["height"] else 10.6
    cam.data.clip_start = .035
    scene.frame_start,scene.frame_end = first,last or len(travel)
    lo=max(0,first-4)
    for i,(y,dist,speed,bank,head,bump,brake) in enumerate(travel[lo:scene.frame_end+3],lo+1):
        yaw = -atan(path(y+.5)-path(y-.5))
        root.location = (path(y),y,height(y,0)-.014)
        root.rotation_euler = (0,bank,yaw)
        wheel.rotation_euler.x = -dist/.355
        front.location.z = -.009-.42*bump-.006*brake
        cy = y-.56
        cam.location = (path(cy)+.62*sin(bank),cy,head+1.54+.008*sin(dist*2.2))
        ahead = -atan((path(y+3.7)-path(cy))/4.26)
        # Camera local -Z points along +Y after a quarter turn.
        from mathutils import Euler
        tilt = math.radians(69+cfg.get("pitch",0))+atan((grade(y+4)-grade(y))/4)*.25-.011*brake
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Euler((0,0,ahead)).to_quaternion() @
                                   Euler((tilt,0,0)).to_quaternion() @
                                   Euler((0,0,-bank*.32)).to_quaternion())
        for item,keys in [(root,("location","rotation_euler")),(wheel,("rotation_euler",)),
                          (front,("location",)),(cam,("location","rotation_quaternion"))]:
            for key in keys:
                item.keyframe_insert(key,frame=i)
    scene.frame_set(first)


def atmosphere(scene,cfg,end,rng):
    weather = cfg["weather"]
    world = scene.world = bpy.data.worlds.new("Canopy light")
    world.use_nodes = True
    tree = world.node_tree
    hdr = tree.nodes.new("ShaderNodeTexEnvironment")
    hdr.image = bpy.data.images.load(cfg["assets"]["paths"]["sky"])
    bg = tree.nodes["Background"]
    tree.links.new(hdr.outputs[0],bg.inputs[0])
    bg.inputs[1].default_value = .62
    sunset = weather=="sunset"
    light((-6,6,4 if sunset else 9),(0,0,0),1.2 if weather in ("rain","snow") else 5.7,
          (1,.44,.15) if sunset else (1,.84,.57),sun=True)
    scene.view_settings.exposure = cfg.get("exposure",0)
    # Depth-based aerial perspective, stable even at low sample counts.
    scene.use_nodes = True
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.start = 3
    world.mist_settings.depth = {"mist":63,"rain":62,"snow":48}.get(weather,115)
    world.mist_settings.falloff = "LINEAR"
    nodes,links = scene.node_tree.nodes,scene.node_tree.links
    mix = nodes.new("CompositorNodeMixRGB")
    mix.inputs[2].default_value = (.68,.74,.75,1) if not sunset else (1,.55,.28,1)
    layer = next(n for n in nodes if n.type=="R_LAYERS")
    links.new(layer.outputs["Mist"],mix.inputs[0])
    links.new(layer.outputs["Image"],mix.inputs[1])
    links.new(mix.outputs[0],next(n for n in nodes if n.type=="COMPOSITE").inputs[0])
    if weather in ("rain","snow") and cfg["seconds"]<=30:
        flakes = weather=="snow"
        v,f = [],[]
        for i in range(end*60):
            y = rng.uniform(-4,end)
            x,z = path(y)+rng.uniform(-5,5),grade(y)+rng.uniform(-2,12)
            w,h = (.012,.018) if flakes else (.002,.096)
            k = len(v)
            v.extend([(x-w,y,z),(x+w,y,z),(x+w+h*.1,y,z+h),(x-w+h*.1,y,z+h)])
            f.append((k,k+1,k+2,k+3))
        mat = paint("CEDFEE",glow=.6)
        for j in range(2):
            drops = mesh("Precipitation",v,f,mat) if j==0 else obj("Layer",drops.data,(0,0,0))
            driver = drops.driver_add("location",2).driver
            driver.expression = f"14 - ((frame*{(1.5 if flakes else 9)/cfg['fps']}+{14*j})%28)"


def build(scene,cfg,travel=None,first=1,last=None):
    global _bends
    bend={"wide":.68,"normal":1.,"winding":1.3}
    rates={"fast":10.6,"flow":8.5,"gentle":6.3}
    length=cfg["seconds"]*.82*sum(rates[cfg.get(f"pace_{i}",cfg["pace"])] for i in range(5))/5
    _bends=([bend[cfg.get(f"bend_{i}","normal")] for i in range(5)],length) if cfg["seconds"]>30 else None
    rng = random.Random(cfg["seed"])
    assets = cfg["assets"]["paths"]
    travel = travel or trajectory(cfg)
    last=last or min(len(travel),30*cfg["fps"])
    wet=cfg["weather"] in ("rain","mist")
    if cfg["seconds"]>30:
        # Deterministic overlapping cells, including shadow casters ahead of each cut.
        start=int((travel[first-1][0]-48)//24)*24
        end=(int((travel[last-1][0]+120)//24)+1)*24
        scene["route_bounds"]=[start,end]
        earth(end,assets,wet,start)
        shared=(load_plants(assets),pbr("Pine",assets["bark"]))
        for cell in range(start,end,24):
            woodland(24,assets,random.Random(cfg["seed"]*100003+cell),cell,shared)
    else:
        end = int(travel[-1][0])+42
        earth(end,assets,wet)
        woodland(end,assets,rng)
    animate(scene,cfg,travel,first,last)
    atmosphere(scene,cfg,end,rng)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = .15
    scene.cycles.transparent_max_bounces = 8
    return travel
