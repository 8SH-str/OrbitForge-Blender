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
    opts = orbitforge.options(["--size",f"{cfg['width']}x{cfg['height']}","--seconds",str(min(30,cfg["seconds"])),
                              "--fps",str(cfg["fps"]),"--samples",str(cfg["samples"])])
    opts.frames=cfg["seconds"]*cfg["fps"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    orbitforge.bpy = bpy
    orbitforge.configure(scene,opts)
    scene.cycles.max_bounces = 2
    if cfg["scene"]=="ride":
        travel = trail.build(scene,cfg)
    else:
        opts.scene,opts.motion,opts.seed = cfg["scene"],cfg["motion"],cfg["seed"]
        opts.theme = cfg.get("theme") or {"sunset":"porcelain","snow":"porcelain","rain":"ink"}.get(cfg["weather"],"midnight")
        if opts.scene=="studio":
            path=cfg.get("assets",{}).get("paths",{}).get("subject")
            palette=list(map(orbitforge.color,orbitforge.THEMES[opts.theme]))
            orbitforge.import_model(Path(path) if path else None,palette,False)
            orbitforge.studio(scene,palette,opts)
        else:
            import locations
            locations.setup(scene,opts)
        scene.view_settings.exposure=cfg.get("exposure",0)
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
        if cfg["scene"]=="ride":
            (root/"motion.json").write_text(json.dumps(travel),encoding="utf8")
        if mode=="layout":
            import viewport_export
            viewport_export.export(scene,root/"viewport")
        bpy.ops.file.pack_all()
        name="scene.blend" if mode=="layout" else "final.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(root/name),relative_remap=False)

if __name__=="__main__":
    main()
