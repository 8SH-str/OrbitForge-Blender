"""Queue regression tests in a temporary library, without network or GPU requirements."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dispatch
import library
import movie


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=root=Path(tmp.name)
        for manager in (patch.multiple(library,BASE=root,CACHE=root/"assets",
                                      PROJECTS=root/"projects",VIDEOS=root/"videos"),
                        patch.object(dispatch,"BASE",root),
                        patch.object(dispatch,"gpu",return_value=("RTX",1500,8192)),
                        patch.object(dispatch,"notify")):
            manager.start()
            self.addCleanup(manager.stop)
        library.setup()
        p=self.project=root/"projects"/"sample"
        p.mkdir()
        movie.write(p/"config.json",dict(scene="car",width=1280,height=720,seconds=1,fps=24))
        movie.write(p/"brief.json",dict(text="汽车环绕"))
        (p/"scene.blend").write_bytes(b"original")

    def enqueue(self,edits=dispatch.DEFAULT):
        return dispatch.enqueue(self.project,"blender",edits,"normal",library.VIDEOS,launch=False)

    def test_quality(self):
        self.assertEqual(dispatch.quality(None,dispatch.gpu(),False)["quality"],"normal")
        self.assertEqual(dispatch.quality(None,("RTX",7200,8192),False)["quality"],"draft")
        level=dispatch.quality("high",("RTX",7400,8192),True)
        self.assertEqual((level["device"],level["width"],level["height"]),("cpu",1080,1920))

    def test_isolated_jobs(self):
        edits=dict(dispatch.DEFAULT)
        first,a=self.enqueue(edits)
        edits.update(zoom=1.22,ev=-.6)
        (self.project/"scene.blend").write_bytes(b"changed")
        second,b=self.enqueue(edits)
        self.assertNotEqual(first,second)
        self.assertEqual((a/"input.blend").read_bytes(),b"original")
        self.assertEqual(json.loads((a/"config.json").read_bytes())["edits"],dispatch.DEFAULT)
        self.assertEqual(json.loads((b/"config.json").read_bytes())["edits"],edits)

    def test_pause_does_not_restart(self):
        uid,path=self.enqueue()
        dispatch.control(uid,"pause",launch=False)
        self.assertTrue((path/"pause.flag").exists())
        with patch("dispatch.execute") as execute:
            dispatch.work()
            execute.assert_not_called()
        dispatch.control(uid,"resume",launch=False)
        self.assertFalse((path/"pause.flag").exists())
        self.assertEqual(dispatch.rows()[0]["state"],"waiting")
        dispatch.update(uid,state="working",done=9)
        dispatch.control(uid,"pause",launch=False)
        self.assertEqual(dispatch.rows()[0]["state"],"stopping")
        dispatch.work()
        self.assertEqual(dispatch.rows()[0]["done"],9)
        self.assertEqual(dispatch.rows()[0]["state"],"paused")

    def test_failure_is_bounded_and_queue_advances(self):
        a,_=self.enqueue()
        b,_=self.enqueue()
        calls=[]
        def execute(row):
            calls.append((row["id"],row["attempts"]))
            if row["id"]==a:
                raise RuntimeError("device lost")
            dispatch.update(b,state="done")
        with patch("dispatch.execute",side_effect=execute):
            dispatch.work()
        self.assertEqual(calls,[(a,0),(a,1),(b,0)])
        self.assertEqual({r["id"]:r["state"] for r in dispatch.rows()},{a:"failed",b:"done"})

    def test_asset_count(self):
        model=library.CACHE/"vase"
        model.mkdir()
        (model/"vase.gltf").write_bytes(b"abc")
        for p in (self.project,self.project,self.root/"second"):
            library.remember(p,{"sources":{"subject":"https://polyhaven.com/a/vase"}})
        self.assertEqual(list(library.inventory()),[("模型",model,3,2)])

    def test_layout_only(self):
        movie.write(self.project/"brief.json",dict(text="展示",codex=False,seconds=6,
                                                    vertical=False,quality="normal",asset_id="vase"))
        with patch("movie.prepare",return_value={"sources":{}}) as prepare, \
             patch("movie.subprocess.run") as run, patch("movie.copilot.plan") as plan:
            run.return_value.returncode=0
            movie.run(self.project,"blender","layout",lambda _:None)
            self.assertEqual(run.call_count,1)
            self.assertEqual(run.call_args.args[0][-1],"layout")
            plan.assert_not_called()
            prepare.assert_called_once_with(movie.CACHE,subject="vase")
