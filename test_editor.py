"""Editor regression tests. All imported assets and render checks stay in temporary folders."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import changes
import dispatch
import library
import movie
import resources


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=p=Path(tmp.name)
        for m in (patch.multiple(library,BASE=p,CACHE=p/"cache",PROJECTS=p/"projects",VIDEOS=p/"videos"),
                  patch.object(dispatch,"BASE",p)):
            m.start()
            self.addCleanup(m.stop)
        library.setup()
        self.edits=dict(dispatch.DEFAULT,look=changes.look("sun"),objects={})
        with patch("copilot.call",side_effect=lambda prompt,fields:{k:"keep" for k in fields}):
            self.cmd=changes.describe("","","")
        self.project=p/"projects"/"项目"
        self.project.mkdir()

    def test_partial_dialog_edits(self):
        self.cmd.update(time="dusk",fog="less",wind="more")
        x=changes.revised(self.edits,self.cmd,None)
        self.assertEqual(x["look"]["time"],"dusk")
        self.assertEqual(x["look"]["wind"],.75)
        self.assertEqual(x["look"]["fog"],.6)
        self.assertEqual(x["look"]["weather"],"sun")
        self.assertEqual(self.edits["look"],changes.look("sun"))

    def test_selection_required(self):
        self.cmd["move"]="delete"
        with self.assertRaises(ValueError):
            changes.revised(self.edits,self.cmd,None)
        edited=changes.revised(self.edits,self.cmd,"A")
        self.assertTrue(edited["objects"]["A"]["hidden"])
        self.assertFalse(self.edits["objects"])

    def test_stars_and_cache(self):
        library.favorite("one")
        self.assertIn("one",library.stars())
        library.favorite("one")
        self.assertFalse(library.stars())

    def test_gltf_sidecars(self):
        sidecar=self.root/"part.bin"
        src=self.root/"asset.gltf"
        movie.write(src,{"buffers":[{"uri":"part.bin"}]})
        sidecar.write_bytes(b"1")
        old=resources.signature(src)
        sidecar.write_bytes(b"2")
        self.assertNotEqual(old,resources.signature(src))
        movie.write(src,{"buffers":[{"uri":"../other.bin"}]})
        with self.assertRaises(ValueError):
            resources.signature(src)

    def test_snapshot(self):
        p=self.project
        model="1"*64
        folder=changes.resource(p,model)
        folder.mkdir(parents=True)
        (folder/"model.glb").write_bytes(b"mesh")
        self.edits["objects"]["@1"]={"model":model}
        movie.write(p/"brief.json",dict(text="test"))
        movie.write(p/"config.json",dict(scene="car",width=1280,height=720,fps=24,seconds=1))
        (p/"scene.blend").write_bytes(b"BLENDER")
        _,job=dispatch.enqueue(p,"fake",self.edits,"normal",library.VIDEOS,launch=False)
        (folder/"model.glb").write_bytes(b"new")
        self.edits["objects"]["@1"]["hidden"]=True
        self.assertEqual((changes.resource(job,model)/"model.glb").read_bytes(),b"mesh")
        self.assertNotIn("hidden",json.loads((job/"config.json").read_bytes())["edits"]["objects"]["@1"])
        with self.assertRaises(ValueError):
            changes.resource(p,"../untrusted")

    @unittest.skipUnless(os.getenv("BLENDER_EXE"),"Blender integration")
    def test_import_formats(self):
        exe=os.environ["BLENDER_EXE"]
        root=self.root
        code="""import bpy
from pathlib import Path
root=Path(%r)
bpy.ops.object.select_all(action='DESELECT')
ob=bpy.data.objects['Cube']
ob.select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'src.blend'))
bpy.ops.wm.obj_export(filepath=str(root/'src.obj'),export_selected_objects=True)
bpy.ops.wm.stl_export(filepath=str(root/'src.stl'),export_selected_objects=True)
bpy.ops.export_scene.fbx(filepath=str(root/'src.fbx'),use_selection=True)
for fmt,ext in [('GLB','glb'),('GLTF_SEPARATE','gltf')]:
    bpy.ops.export_scene.gltf(filepath=str(root/('src.'+ext)),export_format=fmt,use_selection=True)
"""%str(root)
        subprocess.run([exe,"-b","--factory-startup","--python-exit-code","1","--python-expr",code],
                       check=True,capture_output=True,timeout=90)
        for ext in resources.FORMATS:
            with self.subTest(ext=ext):
                key,new=resources.import_local(exe,root/("src"+ext))
                self.assertTrue(new)
                self.assertTrue((library.generated()/key/"mesh"/"view.json").exists())
                self.assertEqual(resources.import_local(exe,root/("src"+ext)),(key,False))
        self.assertEqual(len(library.items()),6)

    @unittest.skipUnless(os.getenv("BLENDER_EXE") and os.getenv("ORBIT_GUI_TEST"),"desktop and Blender")
    def test_workspace_roundtrip(self):
        from easy import Easy,tk
        from editing import proof_frame
        from types import SimpleNamespace
        exe=os.environ["BLENDER_EXE"]
        project=self.project
        movie.write(project/"brief.json",dict(text="环绕汽车",seconds=1,codex=False,vertical=False,quality="draft"))
        movie.run(project,exe,"layout",lambda _:None)
        w=tk.Tk()
        w.attributes("-alpha",.0)
        self.addCleanup(w.destroy)
        app=Easy(w)
        w.update()
        app.open_project(project)
        self.assertTrue(app.live,app.state.get())
        w.update()
        hit=app.live.pick(.5,.5)
        self.assertTrue(hit[0])
        x,y=app.picture.winfo_width()/2,app.picture.winfo_height()/2
        app.select_hit(SimpleNamespace(x=x,y=y))
        box=app.selected
        app.move_hit(SimpleNamespace(x=x+10,y=y+3))
        self.assertIn("offset",app.xform["objects"][box])
        app.alter("finish","metal")
        app.remove_object()
        app.undo()
        self.assertFalse(app.xform["objects"][box].get("hidden"))
        app.setting("weather","mist")
        app.setting("style","cinema")
        app.setting("focus",True)
        app.draw_live(True)
        app.save_project()
        saved=copy.deepcopy(app.xform)
        app.back()
        app.open_project(project)
        self.assertEqual(app.xform,saved)
        app.leave_live()
        file=proof_frame(project,exe,saved,6,"draft")
        self.assertEqual(file.read_bytes()[:8],b"\x89PNG\r\n\x1a\n")
        self.assertFalse(list(project.rglob("*.mp4")))
