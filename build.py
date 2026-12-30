"""Blender entry point for reproducible preview and packed scene creation."""
import json
import sys
from pathlib import Path
import bpy

sys.path.insert(0,str(Path(__file__).resolve().parent))
import orbitforge
import trail

def main():
    job,mode = sys.argv[sys.argv.index("--")+1:]
    root = Path(job).resolve()
    cfg = json.loads((root/"config.json").read_bytes())
    opts = orbitforge.options(["--size",f"{cfg['width']}x{cfg['height']}","--seconds",str(cfg["seconds"]),
                              "--fps",str(cfg["fps"]),"--samples",str(cfg["samples"])])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    orbitforge.bpy = bpy
    orbitforge.configure(scene,opts)
    scene.cycles.max_bounces = 2
    travel = trail.build(scene,cfg)
    r = scene.render
    r.image_settings.file_format = "PNG"
    r.image_settings.compression = 12
    r.filepath = "//frames/ride_"
    if mode=="preview":
        factor = min(1,640/max(cfg["width"],cfg["height"]))
        r.resolution_x,r.resolution_y = int(cfg["width"]*factor),int(cfg["height"]*factor)
        scene.cycles.samples = 4
        for i,f in enumerate([1,len(travel)//2,len(travel)-1]):
            scene.frame_set(f)
            r.filepath = str(root/f"preview{i}.png")
            bpy.ops.render.render(write_still=True)
    else:
        (root/"motion.json").write_text(json.dumps(travel),encoding="utf8")
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(root/"final.blend"),relative_remap=False)

if __name__=="__main__":
    main()
