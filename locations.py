"""Original procedural sets for OrbitForge. Units are metres."""
import math
import random
from math import sin, cos, pi, tau
import bpy
from mathutils import Vector
from orbitforge import material, color


def paint(hexcode, metallic=0, rough=.43, glow=0):
    m = material(hexcode, color(hexcode), metallic, rough)
    if glow:
        inputs = m.node_tree.nodes.get("Principled BSDF").inputs
        inputs["Emission Color"].default_value = m.diffuse_color
        inputs["Emission Strength"].default_value = glow
    return m


def obj(name, data, loc):
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    return o


def mesh(name, vertices, faces, mat, bevel=0, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.materials.append(mat)
    data.update()
    o = obj(name, data, (0, 0, 0))
    if smooth:
        data.polygons.foreach_set("use_smooth", [True]*len(faces))
    if bevel:
        mod = o.modifiers.new("Edge radius", "BEVEL")
        mod.width, mod.segments, mod.harden_normals = bevel, 3, True
    return o


def box(loc, size, mat, bevel=0):
    verts = [(x*size[0]/2, y*size[1]/2, z*size[2]/2)
             for z in (-1, 1) for x, y in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    o = mesh("Block", verts, [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),
                               (2,3,7,6),(3,0,4,7)], mat, bevel)
    o.location = loc
    return o


def tube(a, b, radius, mat, tip=None, n=32):
    tip = radius if tip is None else tip
    v = Vector(b) - Vector(a)
    rot = v.to_track_quat("Z", "Y")
    verts = [rot @ Vector((r*cos(tau*i/n), r*sin(tau*i/n), z))
             for z, r in [(0,radius),(v.length,tip)] for i in range(n)]
    faces = [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    faces += [tuple(reversed(range(n))),tuple(range(n,2*n))]
    o = mesh("Spindle", verts, faces, mat)
    o.location = a
    return o


def line(points, width, mat):
    data = bpy.data.curves.new("Trim", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth, data.bevel_resolution = width, 2
    s = data.splines.new("POLY")
    s.points.add(len(points)-1)
    for p, xyz in zip(s.points, points):
        p.co = (*xyz, 1)
    data.materials.append(mat)
    return obj("Trim", data, (0, 0, 0))


def light(loc, target, power, tint, size=4, sun=False):
    d = bpy.data.lights.new("Key", "SUN" if sun else "AREA")
    d.energy, d.color = power, tint
    if sun:
        d.angle = .12
    else:
        d.shape, d.size = "DISK", size
    o = obj("Key", d, loc)
    o.rotation_euler = (Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()


def sky(scene, theme):
    horizon, zenith, tint = {
        "midnight": ("FDE6BE","4E9ED3",(1,.83,.63)),
        "porcelain": ("FFAD73","7D80B5",(1,.54,.28)),
        "ink": ("9C90D7","172858",(.54,.66,1))
    }[theme]
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_nodes = True
    tree = scene.world.node_tree
    normal = tree.nodes.new("ShaderNodeTexCoord")
    xyz = tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    for e, col, position in zip(ramp.color_ramp.elements,[horizon,zenith],[0,.36]):
        e.color = (*color(col),1)
        e.position = position
    tree.links.new(normal.outputs["Generated"],xyz.inputs[0])
    tree.links.new(xyz.outputs["Z"],ramp.inputs[0])
    tree.links.new(ramp.outputs[0],tree.nodes["Background"].inputs[0])
    tree.nodes["Background"].inputs[1].default_value = 1.3
    light((-10,6,9),(0,0,0),4.0,tint,sun=True)


def ridge(rng, y, height, mat):
    verts, faces = [], []
    for i in range(81):
        x = (i-40)*3
        h = height*(.65+.22*sin(i*.69)+rng.uniform(-.24,.24))
        verts.extend([(x,y-8,-2),(x,y+rng.uniform(-3,3),h)])
        if i:
            j = 2*i
            faces.extend([(j-2,j,j+1),(j-2,j+1,j-1)])
    mesh("Ridgeline",verts,faces,mat)


def forest(rng, theme):
    ridge(rng, 92, 23, paint("8596A4"))
    ridge(rng, 66, 13, paint("516D7C"))
    ridge(rng, 52, 7, paint("355A61"))
    land, road, edge = paint("617552"), paint("47474A"), paint("E4C693")
    trunk = paint("633D2B")
    leaves = [paint(c) for c in ("1D5042","266450","417755","4C8665","955939")]
    rocks = [paint(c) for c in ("73756B","997C64","9BA192")]
    box((0,20,-.18),(140,110,.34),land)
    phase = rng.random()*tau
    def x(y):
        return 2.45*sin(y*.15+phase)
    def strip(offset,width,mat,z):
        pts = [(x(y)+offset+s*width/2,y,z) for y in range(-18,58) for s in (-1,1)]
        mesh("Trail",pts,[(i,i+1,i+3,i+2) for i in range(0,len(pts)-2,2)],mat)
    strip(0,5.2,road,0)
    for side in (-1,1):
        strip(2.36*side,.065,edge,.009)
        for i in range(103):
            y = rng.uniform(-6,54)
            pos = x(y)+side*rng.uniform(3.6,29)
            h = rng.uniform(3.2,10)
            tube((pos,y,-.1),(pos,y,h*.65),.18,trunk,.09,7)
            base = rng.choice([0,0,1,2,4] if theme=="porcelain" else [0,1,2])
            for k in range(3):
                crown=tube((pos,y,h*(.22+.18*k)),(pos,y,h*(.64+.18*k)),
                           h*(.19-.032*k),leaves[min(4,base+k//2)],.004,9)
                crown.name="Canopy"
        for i in range(65):
            y = rng.uniform(-3,50)
            pos = x(y)+side*rng.uniform(3.5,7)
            h = rng.uniform(.13,.74)
            tube((pos,y,-.1),(pos+.09,y,h*.64),h,rng.choice(rocks),h*.55,5)
    for y in range(-6,50,4):
        o = box((x(y),y,.008),(.08,1.6,.008),edge)
        o.rotation_euler.z = -math.atan(.3675*cos(y*.15+phase))
    return x


def gallery(rng, theme):
    stone = paint("EAD5B7")
    trim = paint("AA7251",.5)
    tiles = [paint(c,0,.24) for c in ("D8BE9D","CAB69F","DBC9AF")]
    lake = paint("33898F",.32,.13)
    box((0,26,-.42),(160,125,.4),lake)
    ridge(rng,77,11,paint("859199"))
    ridge(rng,58,6,paint("527277"))
    for i in range(-4,22):
        for s in (-1,1):
            box((s*.85,i*1.5,-.14),(1.69,1.49,.28),rng.choice(tiles),.012)
    for s in (-1,1):
        box((s*2.6,13,-.15),(1.8,40,.3),stone,.02)
        box((s*1.74,13,.013),(.034,40,.025),trim)
    for i in range(10):
        y = i*3.12
        for s in (-1,1):
            box((s*2.48,y,1.55),(.76,.65,3.1),stone,.04)
            for z in (.19,2.96):
                box((s*2.48,y,z),(.94,.84,.24),stone,.023)
                box((s*2.48,y,z+.13),(.94,.84,.034),trim,.006)
        for side in (-1,1):
            line([(2.47*cos(pi*j/48),y+side*.26,3.1+2.47*sin(pi*j/48))
                  for j in range(49)],.035,trim)
        verts, faces = [], []
        for j in range(49):
            t = pi*j/48
            for r,d in [(2.1,-.32),(2.1,.32),(2.85,.32),(2.85,-.32)]:
                verts.append((r*cos(t),y+d,3.1+r*sin(t)))
            if j:
                for k in range(4):
                    a,b = j*4+k,j*4+(k+1)%4
                    faces.append((a-4,b-4,b,a))
        mesh("Arch",verts,faces,stone,.014)
    for s in (-1,1):
        for i in range(7):
            x = s*(5.4+1.3*rng.random())
            y = 4*i
            tube((x,y,-.3),(x,y,.45),.47,stone)
            tube((x,y,.45),(x,y,3.9+rng.random()),.52,paint("245544"),.02,12)
    tube((0,29,-.25),(0,29,.85),.89,stone)
    line([(1.38*cos(tau*j/72),29,2.25+1.38*sin(tau*j/72)) for j in range(73)],.115,trim)
    return lambda y: 0


def coupe(theme, rng):
    body = paint({"midnight":"0C909B","porcelain":"C73319","ink":"6355B5"}[theme],.58,.22)
    dark, tyre = paint("121A20",.54,.22), paint("151619",.07,.54)
    trim, rim = paint("D9B984",.82,.2), paint("BFC7CB",.84,.19)
    glass = paint("183040",.65,.095)
    optic, tail = paint("FFEBBD",glow=5), paint("FF3013",glow=3)
    # Cross sections along the vehicle, with a shallow fastback roof.
    def shell(sections, mat, edge):
        pts, faces = [], []
        for j,(x,w,z,h,ratio) in enumerate(sections):
            for s,k in [(-1,0),(1,0),(1,.28),(.97,.76),(ratio,1),
                        (-ratio,1),(-.97,.76),(-1,.28)]:
                pts.append((x,w*s,z+h*k))
            if j:
                for k in range(8):
                    a,b = j*8+k,j*8+(k+1)%8
                    faces.append((a-8,b-8,b,a))
        n = len(pts)
        faces.extend([tuple(reversed(range(8))),tuple(range(n-8,n))])
        mesh("Coachwork",pts,faces,mat,edge,True)
    shell([(-2.24,.76,.24,.42,.82),(-2.08,.93,.2,.56,.86),(-1.46,.98,.2,.68,.86),
           (-.63,.94,.2,.63,.86),(.8,.93,.2,.62,.86),(1.52,.99,.2,.66,.84),
           (2.12,.91,.22,.55,.86),(2.23,.85,.28,.46,.85)],body,.085)
    shell([(-1.09,.79,.795,.035,.8),(-.43,.72,.79,.49,.88),(-.26,.71,.79,.54,.9),
           (.58,.72,.79,.53,.9),(1.52,.79,.8,.05,.94)],glass,.045)
    box((.14,0,1.327),(1.05,1.29,.064),body,.03)
    for s in (-1,1):
        line([(-1.07,s*.78,.835),(-.38,s*.635,1.32),(.63,s*.635,1.31),
              (1.52,s*.77,.864)],.035,body)
        line([(.39,s*.7,1.29),(.52,s*.79,.83)],.04,dark)
        line([(-1.07,s*.79,.838),(1.5,s*.8,.853)],.013,trim)
        box((-.78,s*.965,.905),(.23,.17,.086),body,.042)
        box((.72,s*.936,.68),(.23,.025,.032),trim,.009)
        box((0,s*.946,.22),(2.04,.056,.088),dark,.024)
        for x in (-1.42,1.42):
            def axle(a,b,r,mat):
                tube((x,s*a,.415),(x,s*b,.415),r,mat,n=48)
            axle(.8,1.03,.415,tyre)
            axle(1.03,1.04,.323,rim)
            axle(1.04,1.05,.295,dark)
            for j in range(10):
                t = j*tau/10
                spoke = box((x+.166*cos(t),s*1.057,.415+.166*sin(t)),(.288,.024,.039),trim,.008)
                spoke.rotation_euler.y = -t-.13
            axle(1.065,1.08,.081,rim)
        box((-2.233,s*.55,.575),(.072,.404,.105),dark,.032)
        box((-2.272,s*.55,.583),(.015,.336,.036),optic,.007)
        box((2.23,s*.42,.59),(.026,.69,.054),tail,.01)
    box((-2.244,0,.35),(.068,1.15,.143),dark,.033)
    box((-2.236,0,.234),(.12,1.55,.044),trim,.019)
    for j in range(-10,11):
        box((-2.281,j*.049,.35),(.01,.018,.11),rim)
    floor = paint("222936",.24,.27)
    tube((0,0,-.19),(0,0,-.005),3.05,floor,n=120)
    tube((0,0,-.22),(0,0,-.19),3.04,optic,n=120)
    box((0,0,-.3),(150,150,.1),paint("101823",.08,.32))
    for i in range(24):
        t = tau*i/24
        box((21*cos(t),21*sin(t),3),(.17,.17,6.5),optic)
    light((-3,-4,6),(0,0,0),1100,(1,.85,.71),5)
    light((4,3,4),(0,0,0),1400,(.55,.79,1),4)
    light((0,0,6),(0,0,0),780,(1,1,1),5)
    return lambda y: 0


def setup(scene, args):
    rng = random.Random(args.seed)
    if args.scene == "car":
        scene.world = bpy.data.worlds.new("Stage")
        scene.world.color = (.023,.034,.067)
        path = coupe(args.theme,rng)
    else:
        sky(scene,args.theme)
        path = (forest if args.scene=="forest" else gallery)(rng,args.theme)
    camera = obj("Tracking camera",bpy.data.cameras.new("Lens"),(0,0,0))
    scene.camera = camera
    scene.frame_start, scene.frame_end = 1,args.frames
    camera.rotation_mode = 'QUATERNION'
    camera.data.lens = (43 if args.scene=="car" else 25)
    prev = None
    loop = args.motion == "orbit"
    steps = args.frames if loop else args.frames-1
    # Keep long timelines editable without baking hundreds of thousands of keys.
    for i in sorted(set(range(0,steps,max(1,steps//360))) | {steps}):
        t = i/steps
        if args.reverse:
            t = 1-t
        u = t*t*(3-2*t)
        if args.scene=="car":
            a = -.79 + .14*sin(args.seed)
            if loop:
                a += t*tau
            elif args.motion=="crane":
                a += 1.5*u
            radius = (7.42 if loop else 9.5-2.28*u)*max(1,args.height/args.width)
            height = 1.38 + (.86+.64*cos(tau*t) if loop else (4*u if args.motion=="crane" else .71*(1-u)))
            loc = (-radius*cos(a),radius*sin(a),height)
            target = (0,0,.65)
        else:
            y = -3+(26*t if args.motion=="pov" else 19*u)
            bob = .026*sin(12*tau*t) if args.motion=="pov" else 0
            h = (1.58+bob if args.motion=="pov" else 1.1+(.88 if args.motion=="dolly" else 3.5)*u)
            x = path(y)
            loc = (x+.032*sin(6*tau*t),y,h)
            target = (path(y+5),y+5,1.62 if args.scene=="forest" else 2.22)
        camera.location = loc
        q = (Vector(target)-camera.location).to_track_quat("-Z","Y")
        if prev and q.dot(prev)<0:
            q.negate()
        camera.rotation_quaternion = prev = q
        for key in ("location","rotation_quaternion"):
            camera.keyframe_insert(key,frame=i+1)
    scene.frame_set(1)
