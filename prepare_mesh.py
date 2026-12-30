"""Convert a trusted local asset into a static, self-contained scene prop."""
import sys
from pathlib import Path
import bpy
from mathutils import Matrix,Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
import viewport_export


def main():
    args=sys.argv[sys.argv.index("--")+1:]
    if args[0]=="index":
        viewport_export.export(bpy.context.scene,Path(args[1]))
        return
    source,root=map(Path,args[:2])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    ext=source.suffix.lower()
    if ext==".blend":
        with bpy.data.libraries.load(str(source),link=False) as (src,dst):
            dst.objects=list(src.objects)
        for obj in dst.objects:
            if obj:
                scene.collection.objects.link(obj)
    else:
        loader={".fbx":bpy.ops.import_scene.fbx,".glb":bpy.ops.import_scene.gltf,
                ".gltf":bpy.ops.import_scene.gltf,".obj":bpy.ops.wm.obj_import,".stl":bpy.ops.wm.stl_import}
        loader[ext](filepath=str(source))
    bpy.context.view_layer.update()
    graph=bpy.context.evaluated_depsgraph_get()
    meshes=[]
    # Freeze evaluated geometry. Discard cameras, animation, rigging and scripts.
    for obj in list(scene.objects):
        if obj.type not in ("MESH","CURVE","FONT") or obj.hide_render:
            continue
        evaluated=obj.evaluated_get(graph)
        mesh=bpy.data.meshes.new_from_object(evaluated,depsgraph=graph)
        if not len(mesh.polygons):
            continue
        mesh.transform(obj.matrix_world)
        if obj.matrix_world.to_3x3().determinant()<0:
            mesh.flip_normals()
        meshes.append(mesh)
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    if not meshes:
        raise ValueError("没有可用的静态网格")
    for mesh in meshes:
        scene.collection.objects.link(bpy.data.objects.new("Part",mesh))
    bpy.context.view_layer.update()
    points=[Vector(v) for obj in scene.objects for v in obj.bound_box]
    lo,hi=[Vector([op(p[i] for p in points) for i in range(3)]) for op in (min,max)]
    length=max(hi-lo)
    if length<1e-7:
        raise ValueError("模型尺寸太小")
    pivot=(lo+hi)*.5
    pivot.z=lo.z
    fit=Matrix.Scale(1.5/length,4)@Matrix.Translation(-pivot)
    for mesh in meshes:
        mesh.transform(fit)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(root/"model.glb"),export_format="GLB",export_apply=True)
    if "thumb" in args:
        from model_builder import thumbnail
        thumbnail(root,scene)
    else:
        bpy.ops.object.camera_add(location=(0,-4,1))
        scene.camera=bpy.context.object
    scene.frame_start=scene.frame_end=1
    viewport_export.export(scene,root/"mesh")


if __name__=="__main__":
    main()
