"""Offline regression tests plus opt-in cached asset and desktop smoke tests."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import foley
import haven
import movie


class Planning(unittest.TestCase):
    def test_local(self):
        self.assertEqual(movie.local("第一人称在森林里骑行，雨后清晨")["weather"],"mist")
        self.assertEqual(movie.local("森林下坡骑行，下雪")["weather"],"snow")
        self.assertEqual(movie.local("沿森林公路快速下坡")["pace"],"fast")
        self.assertEqual(movie.local("环绕汽车")["scene"],"car")

    def test_dimensions(self):
        shot = movie.config(movie.local("森林骑行"),6,True,"normal")
        self.assertEqual((shot["width"],shot["height"],shot["fps"]),(720,1280,24))
        with self.assertRaises(ValueError):
            movie.config(shot,10801,False,"normal")

    def test_review(self):
        cfg = dict(pitch=0,exposure=0,seed=91)
        self.assertFalse(movie.repair(cfg,{"quality":"pass"}))
        movie.repair(cfg,{"quality":"adjust","aim":"higher","exposure":"brighter"})
        self.assertGreater(cfg["pitch"],0)
        self.assertGreater(cfg["exposure"],0)
        movie.repair(cfg,{"quality":"blocked"})
        self.assertNotEqual(cfg["seed"],91)

    def test_retry_is_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            movie.write(job/"brief.json",dict(text="森林",vertical=False,seconds=6,
                                             codex=True,quality="draft"))
            with patch("movie.copilot.plan",return_value=movie.local("森林")), \
                 patch("movie.prepare",return_value={"sources":{}}), \
                 patch("movie.subprocess.run") as run, \
                 patch("movie.copilot.review",return_value={"quality":"blocked"}) as check:
                run.return_value.returncode = 0
                with self.assertRaises(ValueError):
                    movie.run(job,"fake","preview",lambda s:None)
                self.assertEqual(run.call_count,2)
                self.assertEqual(check.call_count,2)

    def test_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)/"x"
            spec = {"url":"https://dl.polyhaven.org/x","size":3,"md5":"900150983cd24fb0d6963f7d28e17f72"}
            with patch("haven.read",return_value=b"abc") as read:
                haven.fetch((f,spec))
                haven.fetch((f,spec))
                self.assertEqual(read.call_count,1)
                f.write_bytes(b"bad")
                haven.fetch((f,spec))
                self.assertEqual(read.call_count,2)

    def test_stereo(self):
        with tempfile.TemporaryDirectory() as folder:
            dst = Path(folder)/"ride.wav"
            foley.synth([(0,0,7,0,0,.05,0)]*24,24,dst)
            with wave.open(str(dst)) as f:
                self.assertEqual((f.getnchannels(),f.getnframes()),(2,44100))

    @unittest.skipUnless(os.getenv("ORBIT_GUI_TEST"),"set ORBIT_GUI_TEST=1")
    def test_home(self):
        from easy import Easy,tk
        window = tk.Tk()
        window.withdraw()
        self.addCleanup(window.destroy)
        app = Easy(window)
        app.ai.set(False)
        app.example("林间骑行")
        self.assertEqual(movie.local(app.brief()["text"])["scene"],"ride")
        self.assertEqual(str(app.finish["state"]),"disabled")
        app.example("产品展示")
        self.assertIn("圆环",app.brief()["text"])
        app.ai.set(True)
        self.assertIn("花瓶",app.brief()["text"])
        self.assertEqual(app.path.name,"vase.png")
        app.approved=app.brief()
        app.switch("ready")
        self.assertEqual(str(app.finish["state"]),"normal")
        app.duration.set(12)
        self.assertEqual(app.mode,"dirty")
        self.assertEqual(str(app.finish["state"]),"disabled")
        app.example("建筑漫游")
        self.assertEqual(app.path.name,"gallery.png")

    @unittest.skipUnless(os.getenv("ORBITFORGE_CACHE") and os.getenv("BLENDER_EXE"),
                         "set cache and Blender paths for a real render")
    def test_render_and_resume(self):
        exe = os.environ["BLENDER_EXE"]
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            movie.write(job/"brief.json",dict(text="雨中森林骑行",vertical=True,seconds=1,
                                             codex=False,quality="draft"))
            movie.run(job,exe,"preview")
            self.assertTrue((job/"preview2.png").is_file())
            movie.run(job,exe,"final")
            self.assertIn(b"ftyp",(job/"ride.mp4").read_bytes()[:24])
            (job/"ride.mp4").rename(job/"original.mp4")
            frames = sorted((job/"frames").glob("frame*.png"))
            self.assertEqual(len(frames),24)
            stamp = frames[0].stat().st_mtime_ns
            frames[2].write_bytes(b"damaged")
            movie.run(job,exe,"final")
            self.assertEqual(stamp,frames[0].stat().st_mtime_ns)
            self.assertTrue(frames[2].stat().st_size>1000)
