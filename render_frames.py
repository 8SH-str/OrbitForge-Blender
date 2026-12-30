"""Cache Blender frames safely and use Blender's built-in video encoder."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import time
import zlib

import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))


def complete(file,width,height):
    if not file.is_file() or file.stat().st_size<45:
        return False
    with file.open("rb") as src:
        head = src.read(24)
        if not head.startswith(b"\x89PNG\r\n\x1a\n") or head[16:]!=struct.pack(">II",width,height):
            return False
        src.seek(8)
        while True:
            chunk=src.read(8)
            if len(chunk)!=8:
                return False
            size=int.from_bytes(chunk[:4],"big")
            if size>64*1024*1024:
                return False
            data=src.read(size)
            if len(data)!=size or src.read(4)!=struct.pack(">I",zlib.crc32(data,zlib.crc32(chunk[4:]))):
                return False
            if chunk[4:]==b"IEND":
                return size==0


def wait_guard(root):
    while (root/"hot.flag").exists() and not (root/"pause.flag").exists():
        time.sleep(1)
    return (root/"pause.flag").exists()


def render():
    blend = Path(bpy.data.filepath)
    root = blend.parent
    scene = bpy.context.scene
    managed="--managed" in sys.argv
    partial="--part" in sys.argv
    rebuild="--rebuild" in sys.argv
    if partial:
        pos=sys.argv.index("--part")
        first,last=map(int,sys.argv[pos+1:pos+3])
        root=Path(sys.argv[pos+3])
    if rebuild:
        import trail
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene=bpy.context.scene
        config=json.loads((root/"config.json").read_bytes())
        scene.render.fps=config["fps"]
        scene.render.engine="CYCLES"
        motion=json.loads((root/"motion.json").read_bytes())
        trail.build(scene,config,motion,first,last)
        del motion
    if managed:
        settings=json.loads((root/"config.json").read_bytes())
        if rebuild or blend.name=="input.blend":
            edits=settings["edits"]
            import finish_scene
            finish_scene.apply(scene,settings,root)
            camera=scene.camera.data
            if camera.type=="ORTHO":
                camera.ortho_scale/=edits["zoom"]
            else:
                camera.lens*=edits["zoom"]
            w,h=settings["width"],settings["height"]
            camera.shift_x-=edits["x"]*w/max(w,h)
            camera.shift_y-=edits["y"]*h/max(w,h)
            scene.view_settings.exposure+=edits["ev"]
            scene.cycles.samples=settings["samples"]
            scene.render.resolution_x,scene.render.resolution_y=w,h
            scene.render.resolution_percentage=100
            blend=root/"final.blend"
            if not rebuild:
                temp=root/"freezing.blend"
                bpy.ops.wm.save_as_mainfile(filepath=str(temp),copy=True,relative_remap=False)
                temp.replace(blend)
    frames = root/"frames"
    frames.mkdir(exist_ok=True)
    tag = frames/"project.sha256"
    with ((root/"config.json") if partial else blend).open("rb") as f:
        digest = hashlib.file_digest(f,"sha256").hexdigest()
    if tag.exists() and tag.read_text()!=digest or not tag.exists() and any(frames.iterdir()):
        raise ValueError("Project changed, use a fresh output folder")
    temp_tag=root/"frame-tag.tmp"
    temp_tag.write_text(digest)
    temp_tag.replace(tag)
    r = scene.render
    w,h,fps,n = r.resolution_x,r.resolution_y,r.fps,scene.frame_end
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import orbitforge
    orbitforge.bpy = bpy
    opts = orbitforge.options(["--size",f"{w}x{h}","--fps",str(fps),"--still",
                               "--samples",str(scene.cycles.samples)])
    if "--cpu" in sys.argv:
        opts.device = "cpu"
        scene.cycles.device = "CPU"
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    orbitforge.configure(scene,opts)
    if "--proof" in sys.argv:
        scene.frame_set(int(settings["proof"])+1)
        r.filepath=str(root/"proof.png")
        bpy.ops.render.render(write_still=True)
        return
    names = []
    elapsed=None
    if not partial:
        first,last=1,n
    else:
        n=settings["seconds"]*fps
        if not 1<=first<=last<=n or last>scene.frame_end:
            raise ValueError("Invalid segment range")
    for j in range(first,last+1):
        if managed and wait_guard(root):
            return
        image = frames/f"frame{j:06d}.png"
        names.append(image)
        if not complete(image,w,h):
            start=time.monotonic()
            scene.frame_set(j)
            tmp = frames/"partial.png"
            r.filepath = str(tmp)
            bpy.ops.render.render(write_still=True)
            if not complete(tmp,w,h):
                raise RuntimeError("Frame interrupted")
            tmp.replace(image)
            delta=time.monotonic()-start
            elapsed=delta if elapsed is None else .72*elapsed+.28*delta
            if managed:
                record=root/"report.tmp"
                record.write_text(json.dumps(dict(frame=j,eta=round((n-j)*elapsed))))
                record.replace(root/"progress.json")
        print(f"FRAME {j}/{n}",flush=True)
    if partial:
        return
    movie = bpy.data.scenes.new("Delivery")
    editor = movie.sequence_editor_create()
    strips = editor.strips if hasattr(editor,"strips") else editor.sequences
    clip = strips.new_image("Forest",str(names[0]),1,1)
    for image in names[1:]:
        clip.elements.append(image.name)
    clip.frame_final_duration = n
    movie.frame_end = n
    enc = movie.render
    enc.fps,enc.fps_base = fps,1
    enc.resolution_x,enc.resolution_y,enc.resolution_percentage = w,h,100
    movie.view_settings.view_transform = "Standard"
    enc.image_settings.file_format = "FFMPEG"
    enc.ffmpeg.format,enc.ffmpeg.codec = "MPEG4","H264"
    enc.ffmpeg.constant_rate_factor = "HIGH"
    if (root/"ride.wav").is_file():
        strips.new_sound("Wheels",str(root/"ride.wav"),2,1)
        enc.ffmpeg.audio_codec = "AAC"
        enc.ffmpeg.audio_bitrate = 192
    tmp = root/"encoding.mp4"
    enc.filepath = str(tmp)
    bpy.ops.render.render(animation=True,scene=movie.name)
    if not tmp.is_file() or tmp.stat().st_size<1000:
        raise RuntimeError("Video encode failed")
    tmp.replace(root/("video.mp4" if managed and settings["scene"]!="ride" else "ride.mp4"))

if __name__=="__main__":
    render()
