"""Cache Blender frames safely and use Blender's built-in video encoder."""
from pathlib import Path
import hashlib
import json
import struct

import bpy


def complete(file,width,height):
    if not file.is_file() or file.stat().st_size<45:
        return False
    with file.open("rb") as src:
        head = src.read(24)
        src.seek(-12,2)
        return (head.startswith(b"\x89PNG\r\n\x1a\n") and head[16:]==struct.pack(">II",width,height)
                and src.read()==bytes.fromhex("0000000049454e44ae426082"))


def render():
    blend = Path(bpy.data.filepath)
    root = blend.parent
    frames = root/"frames"
    frames.mkdir(exist_ok=True)
    tag = frames/"project.sha256"
    with blend.open("rb") as f:
        digest = hashlib.file_digest(f,"sha256").hexdigest()
    if tag.exists() and tag.read_text()!=digest or not tag.exists() and any(frames.iterdir()):
        raise ValueError("Project changed, use a fresh output folder")
    tag.write_text(digest)
    scene = bpy.context.scene
    r = scene.render
    w,h,fps,n = r.resolution_x,r.resolution_y,r.fps,scene.frame_end
    import sys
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
    names = []
    for j in range(1,n+1):
        image = frames/f"frame{j:06d}.png"
        names.append(image)
        if not complete(image,w,h):
            scene.frame_set(j)
            tmp = frames/"partial.png"
            r.filepath = str(tmp)
            bpy.ops.render.render(write_still=True)
            if not complete(tmp,w,h):
                raise RuntimeError("Frame interrupted")
            tmp.replace(image)
        print(f"FRAME {j}/{n}",flush=True)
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
    strips.new_sound("Wheels",str(root/"ride.wav"),2,1)
    enc.ffmpeg.audio_codec = "AAC"
    enc.ffmpeg.audio_bitrate = 192
    tmp = root/"encoding.mp4"
    enc.filepath = str(tmp)
    bpy.ops.render.render(animation=True,scene=movie.name)
    if not tmp.is_file() or tmp.stat().st_size<1000:
        raise RuntimeError("Video encode failed")
    tmp.replace(root/"ride.mp4")

if __name__=="__main__":
    render()
