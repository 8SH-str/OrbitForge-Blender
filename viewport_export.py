"""Export lightweight geometry and evaluated animation to the local OpenGL viewer."""
from pathlib import Path
import json
import bpy
import numpy as np


def array(seq,prop,n,dtype=np.float32):
    data=np.empty(len(seq)*n,dtype=dtype)
    seq.foreach_get(prop,data)
    return data.reshape(-1,n)


def extract(o,graph):
    evaluated=o.evaluated_get(graph)
    m=evaluated.to_mesh()
    try:
        m.calc_loop_triangles()
        tri=array(m.loop_triangles,"loops",3,np.int32)
        if not tri.size:
            return
        ids=array(m.loops,"vertex_index",1,np.int32).reshape(-1)
        v=array(m.vertices,"co",3)[ids]
        normals=array(m.vertices,"normal",3)[ids]
        uv=array(m.uv_layers.active.data,"uv",2) if m.uv_layers.active else np.zeros((len(ids),2))
        attr=m.attributes.get("Rut")
        rut=array(attr.data,"value",1)[ids] if attr else np.zeros((len(ids),1))
        table=np.column_stack((v,normals,uv,rut))
        mats=array(m.loop_triangles,"material_index",1,np.int32).reshape(-1)
        for index in np.unique(mats):
            sel=tri[mats==index]
            # Keep connected surfaces intact. Instances share the same vertex buffer.
            material=o.material_slots[index].material if index<len(o.material_slots) else None
            yield np.ascontiguousarray(table[sel.ravel()],dtype="f4"),material
    finally:
        evaluated.to_mesh_clear()


def appearance(mat,root,images):
    base=[.46,.5,.52]
    names=[]
    if mat:
        base=list(mat.diffuse_color[:3])
        if mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type=="BSDF_PRINCIPLED":
                    base=list(node.inputs["Base Color"].default_value[:3])
                if node.type=="TEX_IMAGE" and node.image and node.image.colorspace_settings.name=="sRGB":
                    im=node.image
                    if im.name not in images:
                        file=root/f"texture{len(images)}.png"
                        raw=im.packed_file
                        if raw:
                            file.write_bytes(raw.data)
                        elif im.filepath:
                            file.write_bytes(Path(bpy.path.abspath(im.filepath)).read_bytes())
                        images[im.name]=file.name
                    names.append(images[im.name])
    return base,names[:2]


def export(scene,root):
    root.mkdir(exist_ok=True)
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type=="TEX_ENVIRONMENT" and n.image:
                sky=n.image
                raw=sky.packed_file
                if raw:
                    (root/"environment.hdr").write_bytes(raw.data)
                elif sky.filepath and Path(bpy.path.abspath(sky.filepath)).is_file():
                    (root/"environment.hdr").write_bytes(Path(bpy.path.abspath(sky.filepath)).read_bytes())
                break
    scene.frame_set(1)
    graph=bpy.context.evaluated_depsgraph_get()
    view=scene.camera
    r=scene.render
    lens=view.calc_matrix_camera(graph,x=r.resolution_x,y=r.resolution_y)
    chunks,groups,images,slots,finishes=[],{}, {},[],[]
    for o in scene.objects:
        if o.hide_render or o.type not in {"MESH","CURVE"}:
            continue
        parent=o
        while parent and not parent.animation_data:
            parent=parent.parent
        key=(o.data.name,tuple(s.material.name if s.material else "" for s in o.material_slots),
             parent.name if parent else "",o.name if o.modifiers else "")
        if key not in groups:
            groups[key]=(o,parent,[],[])
        relative=parent.matrix_world.inverted_safe() @ o.matrix_world if parent else o.matrix_world
        groups[key][2].append(np.asarray(relative))
        groups[key][3].append(o.name)
    motion={}
    with (root/"scene.bin").open("wb") as file:
        for source,parent,transforms,names in groups.values():
            if parent:
                motion[parent.name]=parent
            for verts,mat in extract(source,graph):
                color,textures=appearance(mat,root,images)
                chunks.append([len(verts),len(transforms),parent.name if parent else "",color,textures])
                slots.append(names)
                bsdf=next((n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None) if mat and mat.use_nodes else None
                finishes.append([float(bsdf.inputs[k].default_value) for k in ("Roughness","Metallic")] if bsdf else [.55,0])
                verts.tofile(file)
                np.asarray(transforms,dtype="f4").transpose(0,2,1).copy().tofile(file)
    frames=[]
    preview_end=min(scene.frame_end,30*r.fps)
    for frame in range(1,preview_end+1):
        scene.frame_set(frame)
        frames.append([np.asarray(view.matrix_world.inverted_safe())]+
                      [np.asarray(o.matrix_world) for o in motion.values()])
    np.asarray(frames,dtype="f4").tofile(root/"keys.bin")
    scene.frame_set(1)
    meta=dict(parts=chunks,slots=slots,finishes=finishes,parents=list(motion),projection=np.asarray(lens).tolist(),
              width=r.resolution_x,height=r.resolution_y,fps=r.fps,frames=preview_end,
              ev=scene.view_settings.exposure)
    (root/"view.json").write_text(json.dumps(meta),encoding="utf8")
