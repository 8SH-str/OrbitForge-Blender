"""OrbitForge — run with Blender 4.3 in background mode. See README.md."""
import argparse
import math
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))

MOTIONS = {"studio": ("orbit",), "car": ("orbit","dolly","crane"),
           "gallery": ("dolly","pov","crane"), "forest": ("pov","dolly","crane")}

FORMATS = {".glb", ".gltf", ".obj", ".stl"}
THEMES = {
    "midnight": ("101923", "3CCBC2", "16437D", "FFC377"),
    "porcelain": ("D9D4CB", "E36947", "622647", "F6C76A"),
    "ink": ("15151B", "DBE3FF", "5447BD", "BBCFFF"),
}


def options(argv):
    from director import expand
    argv = expand(argv)
    p = argparse.ArgumentParser(description="Render OrbitForge scenes in Blender 4.3")
    p.add_argument("--scene", choices=MOTIONS, default="studio")
    p.add_argument("--motion", choices=["auto","orbit","dolly","crane","pov"], default="auto")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--prompt", help="offline scene description, explicit options take precedence")
    p.add_argument("models", nargs="*", type=Path, help="GLB, glTF, OBJ or STL")
    p.add_argument("--out", type=Path, default=Path("renders"))
    p.add_argument("--theme", choices=THEMES, default="midnight")
    p.add_argument("--size", default="1280x720", help="even WIDTHxHEIGHT")
    p.add_argument("--seconds", type=float, default=6)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--samples", type=int, default=12)
    p.add_argument("--elevation", type=float, default=27)
    p.add_argument("--exposure", type=float,default=0)
    p.add_argument("--pitch", type=float,default=0)
    p.add_argument("--device", choices=["auto", "cpu"], default="auto")
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--clay", action="store_true", help="replace imported materials")
    p.add_argument("--still", action="store_true", help="render a PNG instead of MP4")
    p.add_argument("--transparent", action="store_true", help="hide the studio floor and world in stills")
    p.add_argument("--blend", action="store_true", help="also save editable project")
    p.add_argument("--dry-run", action="store_true", help="validate and preview outputs without rendering")
    policy = p.add_mutually_exclusive_group()
    policy.add_argument("--overwrite", action="store_true")
    policy.add_argument("--skip-existing", action="store_true", help="skip completed output sets")
    a = p.parse_args(argv)
    if a.motion == "auto":
        a.motion = MOTIONS[a.scene][0]
    if a.motion not in MOTIONS[a.scene]:
        p.error(f"{a.scene} supports {MOTIONS[a.scene]}")
    if a.scene != "studio" and (a.models or a.transparent or a.clay):
        p.error("models, transparent PNG and clay require --scene studio")
    if a.transparent and not a.still:
        p.error("--transparent requires --still (H.264 MP4 has no alpha channel)")
    try:
        size = a.size.lower().translate(str.maketrans("×ｘ*＊", "xxxx"))
        a.width, a.height = map(int, size.split("x"))
        if any(n % 2 or not 64 <= n <= 8192 for n in (a.width, a.height)):
            raise ValueError
    except ValueError:
        p.error("use even dimensions from 64 to 8192, e.g. --size 1080x1920")
    if not (1 <= a.fps <= 120 and 0 < a.seconds <= 3600 and 1 <= a.samples <= 4096):
        p.error("fps 1..120, seconds (0,3600], samples 1..4096 required")
    if not 0 <= a.elevation <= 89:
        p.error("elevation must be in [0,89]")
    for option in ("exposure", "pitch"):
        if not math.isfinite(getattr(a, option)):
            p.error(f"--{option} must be finite")
    a.frames = round(a.fps * a.seconds)
    if a.frames < 2:
        p.error("choose a duration containing at least two frames")
    names = set()
    for model in a.models:
        if model.suffix.lower() not in FORMATS or not model.is_file():
            p.error(f"missing or unsupported model: {model}")
        if model.stem.casefold() in names:
            p.error("use different model filenames for each output")
        names.add(model.stem.casefold())
    return a


def color(code):
    return tuple((int(code[i:i+2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def material(name, rgb, metal=0, rough=.35):
    import bpy
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    inputs = m.node_tree.nodes.get("Principled BSDF").inputs
    inputs["Base Color"].default_value = m.diffuse_color
    inputs["Metallic"].default_value = metal
    inputs["Roughness"].default_value = rough
    return m


def demo(palette):
    # A rounded rectangular annulus, repeated around a half-twisted loop.
    from math import sin, cos, copysign, tau
    from mathutils import Matrix
    verts, faces = [], []
    count = 64
    def curve(v):
        return copysign(abs(v) ** .42, v)
    for y, radius in ((-.024, 1), (.024, 1), (.024, .68), (-.024, .68)):
        for i in range(count):
            t = tau * i / count
            verts.append((.52 * radius * curve(cos(t)), y, .71 * radius * curve(sin(t))))
    for k in range(4):
        for i in range(count):
            a, b = k * count, (k + 1) % 4 * count
            j = (i + 1) % count
            faces.append((a+i, b+i, b+j, a+j))
    mesh = bpy.data.meshes.new("Ribbon profile")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    gold = material("Champagne", palette[3], .85, .22)
    mesh.materials.append(gold)
    for i in range(72):
        t = tau * i / 72
        obj = bpy.data.objects.new(f"Fin {i:02d}", mesh)
        bpy.context.collection.objects.link(obj)
        obj.matrix_world = (Matrix.Rotation(t, 4, "Z") @
                            Matrix.Translation((1.46, 0, 0)) @
                            Matrix.Rotation(t / 2 + .3, 4, "Y"))
        w = .5 + .5 * sin(t + .8)
        rgb = [x*w + y*(1-w) for x, y in zip(palette[1], palette[2])]
        slot = obj.material_slots[0]
        slot.link = "OBJECT"
        slot.material = gold if i % 12 in (0, 1) else material(f"Enamel {i}", rgb, .48, .27)
        bevel = obj.modifiers.new("Rolled edges", "BEVEL")
        bevel.width, bevel.segments = .012, 3
        bevel.harden_normals = True


def import_model(path, palette, clay):
    if not path:
        demo(palette)
        return
    loader = {".glb": bpy.ops.import_scene.gltf, ".gltf": bpy.ops.import_scene.gltf,
              ".obj": bpy.ops.wm.obj_import, ".stl": bpy.ops.wm.stl_import}
    loader[path.suffix.lower()](filepath=str(path.resolve()))
    fallback = material("Satin", palette[1], .32, .31)
    for obj in list(bpy.context.scene.objects):
        if obj.type in ("LIGHT", "CAMERA"):
            obj.hide_render = True
        obj.animation_data_clear()
        if obj.type == "MESH":
            if clay:
                obj.data.materials.clear()
            if not obj.material_slots:
                obj.data.materials.append(fallback)


def studio(scene, palette, args):
    from mathutils import Vector
    bpy.context.view_layer.update()
    objects = list(scene.objects)
    points = [obj.matrix_world @ Vector(c) for obj in objects
              if obj.type == "MESH" and not obj.hide_render for c in obj.bound_box]
    if not points:
        raise ValueError("model contains no renderable mesh")
    lo, hi = [Vector([fn(v[k] for v in points) for k in range(3)]) for fn in (min, max)]
    center = (lo + hi) / 2
    radius = max((p - center).length for p in points)
    if radius <= 1e-9:
        raise ValueError("zero-size model")
    scale = 2 / radius
    pivot = bpy.data.objects.new("Turntable", None)
    scene.collection.objects.link(pivot)
    group = bpy.data.objects.new("Fit", None)
    scene.collection.objects.link(group)
    for obj in objects:
        if not obj.parent:
            obj.parent = group
    group.parent = pivot
    group.location = -center * scale
    group.scale = (scale,) * 3
    for frame, angle in [(1, 0), (args.frames + 1, math.tau * (-1 if args.reverse else 1))]:
        pivot.rotation_euler.z = angle
        pivot.keyframe_insert("rotation_euler", index=2, frame=frame)
    for fc in pivot.animation_data.action.fcurves:
        for point in fc.keyframe_points:
            point.interpolation = "LINEAR"
    scene.frame_start, scene.frame_end = 1, args.frames
    scene.frame_set(1)
    if not args.transparent:
        bpy.ops.mesh.primitive_plane_add(size=2000, location=(0, 0, (lo.z-center.z)*scale-.035))
        bpy.context.object.data.materials.append(material("Sweep", palette[0], .08, .53))
    scene.world = bpy.data.worlds.new("Ambient")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (*palette[0], 1)
    angle = math.radians(args.elevation)
    bpy.ops.object.camera_add(location=(0, -10*math.cos(angle), 10*math.sin(angle)))
    cam = scene.camera = bpy.context.object
    cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    # Bound the projection over the full rotation, including portrait crops.
    r = max(math.hypot(p.x-center.x, p.y-center.y) for p in points) * scale
    h = (hi.z-lo.z) * scale / 2
    aspect = args.width / args.height
    cam.data.ortho_scale = 2.35 * max(r * max(1, 1/aspect),
                                      (r*math.sin(angle)+h*math.cos(angle))*max(1, aspect))
    for name, loc, power, size, tint in [
        ("Softbox", (-3, -4, 6), 850, 4, (1, .91, .82)),
        ("Edge", (2, 3, 4), 1150, 3, (.73, .88, 1)),
        ("Fill", (5, -2, 2), 380, 2, (.83, .94, 1)),
    ]:
        bpy.ops.object.light_add(type="AREA", location=loc)
        light = bpy.context.object
        light.name = name
        light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()
        light.data.energy, light.data.size, light.data.color = power, size, tint


def configure(scene, args):
    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.max_bounces = 4
    # Some distribution builds ship Cycles without OpenImageDenoise.
    try:
        from _cycles import with_openimagedenoise
    except ImportError:
        with_openimagedenoise = True
    scene.cycles.use_denoising = bool(with_openimagedenoise)
    r.use_persistent_data = True
    if args.device == "auto":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
            except (TypeError, ValueError, RuntimeError):
                continue
            if any(d.type == backend for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                if backend == "OPTIX":
                    scene.cycles.use_denoising = True
                    scene.cycles.denoiser = "OPTIX"
                print("Cycles backend:", backend)
                break
    if not scene.cycles.use_denoising:
        print("Denoising unavailable in this build. Consider increasing --samples.")
    r.resolution_x, r.resolution_y, r.resolution_percentage = args.width, args.height, 100
    r.fps, r.fps_base = args.fps, 1
    if args.still:
        r.image_settings.file_format = "PNG"
        r.film_transparent = args.transparent
        r.image_settings.color_mode = "RGBA" if args.transparent else "RGB"
        return
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format, r.ffmpeg.codec = "MPEG4", "H264"
    r.ffmpeg.constant_rate_factor = "HIGH"
    r.image_settings.color_mode = "RGB"


def main(args):
    folder = args.out.resolve()
    # A missing leaf can hide a regular file further up the output path.
    for parent in (folder, *folder.parents):
        if parent.exists():
            if not parent.is_dir():
                raise NotADirectoryError(parent)
            break
    jobs = []
    for path in args.models or [None]:
        name = path.stem if path else ("ribbon" if args.scene=="studio" else args.scene)
        output = folder / (name + (".png" if args.still else ".mp4"))
        project = folder / (name + ".blend")
        targets = [output, project] if args.blend else [output]
        for target in targets:
            if target.is_dir():
                raise IsADirectoryError(target)
        if args.skip_existing and all(f.is_file() and f.stat().st_size for f in targets):
            print("Skipping:", output)
            continue
        if not args.overwrite and any(f.exists() or f.is_symlink() for f in targets):
            raise FileExistsError(f"output exists for {name}, use a new --out or --overwrite to replace")
        jobs.append((path, output, project))

    if args.dry_run:
        for _, output, project in jobs:
            print("Would render:", output)
            if args.blend:
                print("Would save:", project)
        print(f"Planned renders: {len(jobs)}")
        return

    folder.mkdir(parents=True, exist_ok=True)
    # Catch conflicts anywhere in the batch before starting the first render.
    for path, output, project in jobs:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        palette = list(map(color, THEMES[args.theme]))
        if args.scene == "studio":
            import_model(path, palette, args.clay)
            studio(scene, palette, args)
        else:
            import locations
            locations.setup(scene, args)
        configure(scene, args)
        scene.view_settings.exposure = args.exposure
        if args.pitch:
            scene.camera.data.shift_y += math.tan(math.radians(args.pitch)) * (
                .7 if scene.camera.data.type=="ORTHO" else scene.camera.data.lens / 36)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            temp = Path(tmp) / output.name
            if args.blend:
                scene.render.filepath = "//" + output.name
                bpy.ops.file.pack_all()
                bpy.ops.wm.save_as_mainfile(filepath=str(Path(tmp)/project.name), relative_remap=False)
            scene.render.filepath = str(temp)
            if args.still:
                bpy.ops.render.render(write_still=True)
            else:
                bpy.ops.render.render(animation=True)
            if not temp.is_file() or not temp.stat().st_size:
                raise RuntimeError("no render output")
            temp.replace(output)
            if args.blend:
                (Path(tmp)/project.name).replace(project)
        print("Saved:", output)


if __name__ == "__main__":
    if "--" not in sys.argv:
        raise SystemExit("Run: blender -b --factory-startup --python-exit-code 1 -P orbitforge.py --")
    args = options(sys.argv[sys.argv.index("--")+1:])
    if not args.dry_run:
        import bpy
        if not bpy.app.background:
            raise RuntimeError("Run in background mode (-b) to protect your current scene")
    main(args)
