"""Apply non-destructive workspace edits to a Blender render copy."""
import math
import random

import bpy
from mathutils import Matrix,Vector

import changes


def material(obj,state,root):
    finish=state.get("finish","base")
    key=state.get("texture")
    if not key and finish=="base":
        return
    obj.data=obj.data.copy()
    if key:
        import trail
        folder=changes.resource(root,key)
        maps={k:str(next(folder.glob(k+"*.jpg"))) for k in ("Diffuse","nor_gl","Rough")}
        mat=trail.pbr("Library "+key[:6],maps)
        if obj.type=="MESH" and not obj.data.uv_layers:
            nodes=mat.node_tree.nodes
            uv=nodes.new("ShaderNodeTexCoord")
            for node in nodes:
                if node.type=="TEX_IMAGE":
                    node.projection="BOX"
                    node.projection_blend=.22
                    mat.node_tree.links.new(uv.outputs["Generated"],node.inputs["Vector"])
    else:
        rough,metal,tint=changes.SURFACES[finish]
        mat=bpy.data.materials.new(finish)
        mat.use_nodes=True
        nodes=mat.node_tree.nodes
        inputs=nodes.get("Principled BSDF").inputs
        inputs["Base Color"].default_value=(*tint,1)
        inputs["Metallic"].default_value=metal
        inputs["Roughness"].default_value=rough
        if finish=="wood":
            wave=nodes.new("ShaderNodeTexWave")
            wave.inputs["Distortion"].default_value=5
            wave.inputs["Scale"].default_value=7
            ramp=nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color=(.16,.045,.012,1)
            ramp.color_ramp.elements[1].color=(*tint,1)
            mat.node_tree.links.new(wave.outputs[0],ramp.inputs[0])
            mat.node_tree.links.new(ramp.outputs[0],inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def transform(obj,state):
    matrix=obj.matrix_world.copy()
    matrix.translation+=Vector(state.get("offset",[0,0,0]))
    obj.matrix_world=matrix @ Matrix.Rotation(math.radians(state.get("angle",0)),4,"Z") @ Matrix.Scale(state.get("scale",1),4)


def plants(obj,opt):
    if not obj.name.startswith(changes.PLANTS):
        return
    extra=changes.extra_plant(obj.name,opt)
    if extra and not obj.name.startswith("Canopy"):
        clone=obj.copy()
        bpy.context.scene.collection.objects.link(clone)
        clone.location+=Vector(extra[:2]+(0,))
        clone.scale*=extra[2]
        clone.rotation_euler.z+=1.7
    if opt["wind"]:
        phase=changes.wind_phase(obj.name)
        amplitude=changes.wind_amount(obj.name)*opt["wind"]
        # Simple driver expressions supported with automatic script execution disabled.
        driver=obj.driver_add("rotation_euler",1).driver
        driver.expression=f"{obj.rotation_euler.y}+{amplitude}*sin(frame*0.097+{phase})"


def objects(scene,edits,root):
    opt=edits["look"]
    records=edits["objects"]
    for obj in list(scene.objects):
        if obj.type not in ("MESH","CURVE"):
            continue
        if obj.name.startswith(changes.PRECIP) or not changes.visible(obj.name,opt):
            obj.hide_render=True
            continue
        state=records.get(obj.name)
        if state:
            if state.get("hidden"):
                obj.hide_render=True
                continue
            transform(obj,state)
            material(obj,state,root)
        plants(obj,opt)
    for uid,state in records.items():
        if not state.get("model") or state.get("hidden"):
            continue
        before=set(scene.objects)
        path=changes.resource(root,state["model"])/"model.glb"
        bpy.ops.import_scene.gltf(filepath=str(path))
        added=set(scene.objects)-before
        pivot=bpy.data.objects.new(uid,None)
        scene.collection.objects.link(pivot)
        for obj in added:
            if obj.type=="MESH":
                material(obj,state,root)
            if not obj.parent:
                obj.parent=pivot
        transform(pivot,state)
    if edits.get("lift"):
        # Add a world offset without modifying the existing keyframes.
        scene.camera.delta_location.z+=edits["lift"]


def precipitation(scene,snow):
    # Two layers falling through a volume surrounding the camera path.
    from locations import paint,mesh
    rng=random.Random(171)
    centers=[]
    if "route_bounds" in scene:
        import trail
        start,end=scene["route_bounds"]
        for y in range(start,end,3):
            centers.append(Vector((trail.path(y),y,trail.grade(y)+1.5)))
    else:
        for i in range(1,scene.frame_end+1,max(8,scene.frame_end//180)):
            scene.frame_set(i)
            centers.append(scene.camera.matrix_world.translation.copy())
    scene.frame_set(1)
    v,f=[],[]
    route="route_bounds" in scene
    count=len(centers)*130 if route else min(17000,1300+len(centers)*130)
    for index in range(count):
        pos=centers[index//130] if route else rng.choice(centers)
        if route and index%130==0:
            rng.seed(171+round(pos.y))
        x,y,z=[pos[i]+rng.uniform(-11,11) for i in range(3)]
        w,h=(.018,.026) if snow else (.004,.14)
        k=len(v)
        v.extend([(x-w,y-w,z),(x+w,y+w,z),(x+w+.01,y+w,z+h),(x-w+.01,y-w,z+h)])
        f.append((k,k+1,k+2,k+3))
    cloud=mesh("Falling",v,f,paint("DCEAF9",glow=.55))
    for i in range(2):
        obj=cloud if not i else cloud.copy()
        if i:
            scene.collection.objects.link(obj)
        obj.visible_shadow=False
        obj.driver_add("location",2).driver.expression=f"22-((frame*{(1.6 if snow else 10)/scene.render.fps}+{i*22})%44)"


def atmosphere(scene,edits,root):
    opt=edits["look"]
    weather=opt["weather"]
    tint=changes.palette(opt)
    sun=next((o for o in scene.objects if o.type=="LIGHT" and o.data.type=="SUN"),None)
    if not sun:
        data=bpy.data.lights.new("Daylight","SUN")
        sun=bpy.data.objects.new("Daylight",data)
        scene.collection.objects.link(sun)
        data.energy=1.8
    if edits.get("ride"):
        sun.data.energy=5.7
        sun.data.color=(1,.84,.57)
    direction=Vector((-6,6 if edits.get("ride") else -6,4 if opt["time"] in ("dusk","morning") else 9))
    direction.rotate(Matrix.Rotation(math.radians(opt["sun"]),3,"Z"))
    sun.rotation_euler=(-direction).to_track_quat("-Z","Y").to_euler()
    sun.data.angle=.09 if weather=="sun" else .22
    for lamp in (o for o in scene.objects if o.type=="LIGHT"):
        lamp.data.color=tuple(min(1,a*b) for a,b in zip(lamp.data.color,tint))
        if weather in ("rain","snow"):
            lamp.data.energy*=.58
    world=scene.world
    if not world:
        world=scene.world=bpy.data.worlds.new("Sky")
    if edits.get("sky"):
        world.use_nodes=True
        tree=world.node_tree
        node=tree.nodes.new("ShaderNodeTexEnvironment")
        node.image=bpy.data.images.load(str(changes.resource(root,edits["sky"])/"sky.hdr"))
        bg=next(n for n in tree.nodes if n.type=="BACKGROUND")
        tree.links.new(node.outputs[0],bg.inputs["Color"])
        bg.inputs["Strength"].default_value=.8
    if world.use_nodes:
        for node in world.node_tree.nodes:
            if node.type=="BACKGROUND":
                node.inputs["Strength"].default_value*=sum(tint)/3
    if weather in ("rain","snow"):
        precipitation(scene,weather=="snow")
    if weather=="rain":
        for mat in bpy.data.materials:
            if not mat.use_nodes:
                continue
            for node in list(mat.node_tree.nodes):
                if node.type=="BSDF_PRINCIPLED":
                    node.inputs["Coat Weight"].default_value=.32
                    node.inputs["Coat Roughness"].default_value=.12
    # Existing forest mist and the new grading stage share the same depth pass.
    scene.use_nodes=True
    tree=scene.node_tree
    nodes,links=tree.nodes,tree.links
    layer=next(n for n in nodes if n.type=="R_LAYERS")
    out=next(n for n in nodes if n.type=="COMPOSITE")
    img=layer.outputs["Image"]
    if opt["fog"]>0:
        scene.view_layers[0].use_pass_mist=True
        world.mist_settings.start=2
        world.mist_settings.depth={"mist":53,"rain":65,"snow":42}.get(weather,165)/opt["fog"]
        world.mist_settings.falloff="LINEAR"
        mix=nodes.new("CompositorNodeMixRGB")
        mix.inputs[2].default_value=tuple(.72*x for x in tint)+(1,)
        links.new(layer.outputs["Mist"],mix.inputs[0])
        links.new(img,mix.inputs[1])
        img=mix.outputs[0]
    grade=nodes.new("CompositorNodeMixRGB")
    grade.blend_type="MULTIPLY"
    grade.inputs[0].default_value=.55
    grade.inputs[2].default_value=(*tint,1)
    links.new(img,grade.inputs[1])
    links.new(grade.outputs[0],out.inputs[0])
    if opt["rays"]:
        world.use_nodes=True
        nodes=world.node_tree.nodes
        scatter=nodes.new("ShaderNodeVolumeScatter")
        scatter.inputs["Density"].default_value=.012
        scatter.inputs["Anisotropy"].default_value=.48
        output=next(n for n in nodes if n.type=="OUTPUT_WORLD")
        world.node_tree.links.new(scatter.outputs[0],output.inputs["Volume"])
        scene.cycles.volume_bounces=1
    scene.render.use_motion_blur=opt["blur"] or opt["style"]=="sport"
    scene.render.motion_blur_shutter=.27 if opt["style"]=="sport" else .16
    lens=scene.camera.data.dof
    lens.use_dof=opt["focus"]
    lens.focus_distance=max(.1,float(edits.get("distance",5)))
    lens.aperture_fstop=2.4
    if opt["style"] in ("cinema","sport"):
        scene.view_settings.look="AgX - Medium High Contrast"


def apply(scene,settings,root):
    edits=settings["edits"]
    if "look" not in edits:
        return
    scene.frame_set(1)
    objects(scene,edits,root)
    atmosphere(scene,edits,root)
    if edits.get("sky") or edits["objects"]:
        bpy.ops.file.pack_all()
    scene.frame_set(1)
