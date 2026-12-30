"""Trusted Blender-only builder. The design contains data, never executable code."""
import json
from math import radians,tau
from pathlib import Path
import sys

import bpy
from mathutils import Euler,Matrix,Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from model_recipe import validate


def surface(hex_color,finish):
    def linear(x):
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    rgba=tuple(linear(int(hex_color[i:i+2],16)/255) for i in (1,3,5))+(1.,)
    mat=bpy.data.materials.new(finish+" "+hex_color)
    mat.diffuse_color=rgba
    mat.use_nodes=True
    shader=mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=rgba
    shader.inputs["Metallic"].default_value=.82 if finish=="metal" else 0.
    shader.inputs["Roughness"].default_value={
        "metal":.27,"matte":.68,"ceramic":.18,"satin":.34,"wood":.52,"rubber":.85}[finish]
    return mat


def primitive(part,material):
    mesh=bpy.ops.mesh
    shape=part["shape"]
    if shape in ("box","rounded_box"):
        mesh.primitive_cube_add()
    elif shape=="sphere":
        mesh.primitive_uv_sphere_add(segments=40,ring_count=24)
    elif shape=="rock":
        mesh.primitive_ico_sphere_add(subdivisions=2)
    elif shape in ("cylinder","hexagon"):
        mesh.primitive_cylinder_add(vertices=6 if shape=="hexagon" else 48)
    elif shape=="ring":
        mesh.primitive_torus_add(major_radius=.8,minor_radius=.2,major_segments=48,minor_segments=16)
    else:
        mesh.primitive_cone_add(vertices=4 if shape=="pyramid" else 48,radius1=1,
                                radius2=.6 if shape=="frustum" else 0)
    obj=bpy.context.object
    obj.name=shape
    obj.dimensions=part["size"]
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    obj.data.materials.append(material)
    if shape not in ("rock","box","pyramid","hexagon"):
        for poly in obj.data.polygons:
            poly.use_smooth=len(poly.vertices)<=4
    if shape in ("rounded_box","cylinder","hexagon","frustum"):
        bevel=obj.modifiers.new("Soft edges","BEVEL")
        bevel.width=min(part["size"])*(.12 if shape=="rounded_box" else .025)
        bevel.segments=4
        bevel.harden_normals=True
        obj.modifiers.new("Face normals","WEIGHTED_NORMAL")
    transform=Matrix.Translation(Vector(part["center"])) @ Euler(
        tuple(map(radians,part["rotation"])),"XYZ").to_matrix().to_4x4()
    for i in range(part["copies"]):
        item=obj if i==0 else obj.copy()
        if i:
            bpy.context.collection.objects.link(item)
        item.matrix_world=Matrix.Rotation(tau*i/part["copies"],4,"Z") @ transform


def thumbnail(folder,scene):
    points=[obj.matrix_world@Vector(v) for obj in scene.objects for v in obj.bound_box]
    center=Vector([(min(p[k] for p in points)+max(p[k] for p in points))*.5 for k in range(3)])
    radius=max((p-center).length for p in points)
    def place(obj,offset):
        obj.location=center+Vector(offset)*radius
        obj.rotation_euler=(center-obj.location).to_track_quat("-Z","Y").to_euler()
    bpy.ops.object.camera_add()
    cam=scene.camera=bpy.context.object
    cam.data.type="ORTHO"
    cam.data.ortho_scale=radius*2.2
    cam.data.clip_start=radius*.01
    cam.data.clip_end=radius*20
    place(cam,(3,-5,2.7))
    for pos,power in [((-2,-3,4),350),((2,1,3),240),((2,-2,1),80)]:
        bpy.ops.object.light_add(type="AREA")
        lamp=bpy.context.object
        place(lamp,pos)
        lamp.data.size=radius*3
        lamp.data.energy=power*radius**2
    scene.world=bpy.data.worlds.new("Soft light")
    scene.world.color=(.33,.35,.4)
    scene.render.engine="CYCLES"
    scene.cycles.samples=4
    scene.cycles.max_bounces=2
    scene.cycles.use_denoising=False
    scene.render.resolution_x=scene.render.resolution_y=384
    scene.render.resolution_percentage=100
    scene.render.film_transparent=True
    scene.render.image_settings.file_format="PNG"
    scene.render.filepath=str(folder/"thumbnail.png")
    bpy.ops.render.render(write_still=True)


def main():
    folder=Path(sys.argv[sys.argv.index("--")+1]).resolve()
    design=validate(json.loads((folder/"design.json").read_bytes()))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats={}
    for part in design["parts"]:
        key=part["color"],part["finish"]
        if key not in mats:
            mats[key]=surface(*key)
        primitive(part,mats[key])
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"model.blend"))
    bpy.ops.export_scene.gltf(filepath=str(folder/"model.glb"),export_format="GLB",export_apply=True)
    thumbnail(folder,bpy.context.scene)


if __name__=="__main__":
    main()
