"""Asset manager tests. Temporary storage only, no model API traffic."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import library
import movie
import model_recipe


def fixture():
    return dict(name="测试",parts=[dict(shape="rounded_box",size=[1,1,1],center=[0,0,.5],
                                       rotation=[0,0,0],color="#426877",finish="metal",copies=1)])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        paths=patch.multiple(library,BASE=root,CACHE=root/"cache",
                             PROJECTS=root/"projects",VIDEOS=root/"videos")
        paths.start()
        self.addCleanup(paths.stop)
        library.setup()
        self.folder=library.CACHE/"pine_bark"
        self.folder.mkdir()
        (library.CACHE/"pine_bark.json").write_text("{}")
        (self.folder/"Diffuse.jpg").write_bytes(b"original")
        self.job=library.generated()/".building"
        self.job.mkdir()
        movie.write(self.job/"brief.json",{"text":"测试描述"})

    def test_search_rename_and_restore(self):
        item=library.items()[0]
        self.assertTrue(item.matches("松树 贴图"))
        self.assertTrue(item.matches("PINE"))
        library.rename(item,"树皮 01")
        self.assertTrue(library.items()[0].matches("树皮 01"))
        library.move_asset(item)
        self.assertEqual(library.items(),[])
        trashed=library.items(True)[0]
        self.folder.mkdir()
        with self.assertRaises(ValueError):
            library.move_asset(trashed,True)
        self.folder.rmdir()
        library.move_asset(trashed,True)
        self.assertEqual((self.folder/"Diffuse.jpg").read_bytes(),b"original")

    def test_scoped_removal(self):
        from dataclasses import replace
        item=replace(library.items()[0],folder=library.PROJECTS)
        with self.assertRaises(ValueError):
            library.move_asset(item)
        self.assertTrue(library.PROJECTS.exists())

    def test_bad_recipe(self):
        for k,v in [("size",[-1,1,1]),("center",[0,0,float("nan")]),("shape","exec"),
                    ("color","bad"),("copies",1000),("rotation",[90]),("file","output")]:
            plan=fixture()
            plan["parts"][0][k]=v
            with self.assertRaises(ValueError):
                model_recipe.validate(plan)

    def test_failed_generation_not_published(self):
        with patch("copilot.structured",return_value=fixture()),patch("movie.subprocess.run") as proc:
            proc.return_value.returncode=1
            with self.assertRaises(RuntimeError):
                movie.run(self.job,"fake","model",lambda _:None)
        self.assertFalse(list(library.generated().glob("codex_*")))

    @unittest.skipUnless(os.getenv("ORBIT_GUI_TEST"),"opt-in UI check")
    def test_browser_and_reuse(self):
        import easy
        window=easy.tk.Tk()
        window.withdraw()
        self.addCleanup(window.destroy)
        app=easy.Easy(window)
        app.collection(True)
        browser=app.browser
        browser.query.set("树皮")
        self.assertEqual(browser.current().name,"松树皮")
        with patch("asset_browser.messagebox.askyesno",return_value=False):
            browser.remove.invoke()
        self.assertTrue(self.folder.exists())
        with patch("asset_browser.messagebox.askyesno",return_value=True):
            browser.remove.invoke()
        self.assertFalse(self.folder.exists())
        browser.bin.invoke()
        browser.remove.invoke()
        self.assertTrue(self.folder.exists())
        app.set_texts("测试")
        app.selected_model=("codex_"+"1"*32,"测试")
        app.ai.set(False)
        app.base.set(str(library.PROJECTS))
        app.duration.set(12)
        with patch.object(app,"ready",return_value=True),patch.object(app,"start"):
            app.try_shot()
        request=json.loads((app.job/"brief.json").read_bytes())
        self.assertEqual(request["asset_id"],app.selected_model[0])
        self.assertEqual(request["seconds"],12)

    @unittest.skipUnless(os.getenv("ORBIT_MODEL_TEST") and os.getenv("BLENDER_EXE"),"opt-in Blender check")
    def test_blender_round_trip(self):
        exe=os.environ["BLENDER_EXE"]
        spec=fixture()
        for i,shape in enumerate(model_recipe.SHAPES):
            spec["parts"].append(dict(spec["parts"][0],shape=shape,center=[i+1,0,0],
                                      copies=2 if i==0 else 1))
        with patch("copilot.structured",return_value=spec):
            try:
                movie.run(self.job,exe,"model")
                model=next(a for a in library.items() if a.source=="Codex")
                self.assertTrue(model.matches("测试描述"))
                self.assertTrue(model.image.read_bytes().startswith(b"\x89PNG"))
                self.assertGreater((model.folder/"model.blend").stat().st_size,1000)
                project=library.PROJECTS/"test"
                project.mkdir()
                movie.write(project/"brief.json",dict(text="test",asset_id=model.folder.name,
                                                       seconds=1,quality="draft",vertical=False,codex=False))
                movie.run(project,exe,"layout")
                self.assertEqual(next(a for a in library.items() if a.source=="Codex").used,1)
                library.move_asset(model)
                self.assertTrue((project/"scene.blend").is_file())
                self.assertTrue((project/"viewport"/"view.json").is_file())
                self.assertTrue((project/"subject.glb").is_file())
                library.move_asset(library.items(True)[0],True)
                self.assertTrue((model.folder/"model.glb").is_file())
            except Exception:
                for log in library.BASE.rglob("render.log"):
                    print(log.read_bytes()[-1350:])
                raise
