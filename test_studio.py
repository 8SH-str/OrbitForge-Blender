import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from director import interpret
from orbitforge import options


class DirectorTests(unittest.TestCase):
    def test_routing(self):
        for scene, prompts in {
            "car":["展厅里的蓝色汽车","车子环拍","red sports car"],
            "forest":["秋天去山间公路兜风","沿林间小路骑行","pine forest ride"],
            "gallery":["穿过博物馆长廊","参观湖边的建筑","arched gallery walkthrough"],
            "studio":["电商产品展示","studio","rotating product"]
        }.items():
            for prompt in prompts:
                with self.subTest(text=prompt):
                    self.assertEqual(interpret(prompt)["scene"],scene)

    def test_controls(self):
        result = interpret("第一视角穿越森林，夕阳，竖屏 3.5 秒，30帧")
        self.assertEqual(result,dict(scene="forest",theme="porcelain",motion="pov",
                                     size="1080x1920",seconds="3.5",fps="30"))

    def test_override(self):
        a = options(["--prompt","push in on a purple coupe 10s","--seconds","2"])
        self.assertEqual((a.scene,a.theme,a.seconds,a.motion),("car","ink",2,"dolly"))

    def test_unrecognized(self):
        with self.assertRaises(ValueError):
            interpret("海底的鲸鱼")

    def test_incompatible(self):
        import contextlib
        import io
        for argv in [["--scene","car","--motion","pov"],
                     ["--scene","forest","--transparent","--still"]]:
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                options(argv)


@unittest.skipUnless(os.getenv("BLENDER_EXE"),"set BLENDER_EXE for integration tests")
class Scenes(unittest.TestCase):
    def test_camera_paths(self):
        script = """
import bpy, sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import locations, orbitforge
for mode, moves in orbitforge.MOTIONS.items():
    if mode == 'studio':
        continue
    for motion in moves:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = bpy.context.scene
        a = orbitforge.options(['--scene',mode,'--motion',motion,'--fps','12','--seconds','2'])
        locations.setup(s,a)
        assert len(s.objects)>50
        points = []
        for f in range(1,26 if motion=='orbit' else 25):
            s.frame_set(f)
            points.append(s.camera.location.copy())
        assert max((p-points[0]).length for p in points) > 1
        if motion=='orbit':
            assert (points[0]-points[-1]).length<1e-4
        if motion=='pov':
            assert all(1.52<p.z<1.64 for p in points)
        if mode=='gallery':
            assert all(abs(p.x)<.1 and p.z<5 for p in points)
"""
        p = subprocess.run([os.environ["BLENDER_EXE"],"-b","--factory-startup",
                            "--python-exit-code","1","--python-expr",script],
                            cwd=Path(__file__).resolve().parent,stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,timeout=180)
        self.assertEqual(p.returncode,0,p.stdout[-1500:])

    @unittest.skipUnless(os.getenv("ORBIT_GUI_TEST"),"set ORBIT_GUI_TEST=1 on desktop")
    def test_desktop_batch(self):
        from studio import tk, Studio
        window = tk.Tk()
        window.withdraw()
        self.addCleanup(window.destroy)
        app = Studio(window)
        with tempfile.TemporaryDirectory() as d:
            app.out.set(str(Path(d)/"渲染 测试"))
            for k,v in dict(seconds="1",fps="4",samples="1",size="128x160").items():
                app.fields[k].set(v)
            app.enqueue(True)
            self.assertEqual([s["scene"] for s in app.jobs],["car","gallery","forest"])
            app.start()
            try:
                end = time.monotonic()+240
                while app.proc is not None and time.monotonic()<end:
                    window.update()
                    time.sleep(.02)
                self.assertIsNone(app.proc)
                self.assertEqual(app.failures,0,app.status.get())
                self.assertEqual(len(list(app.batch.rglob("*.blend"))),3)
                files = list(app.batch.rglob("*.mp4"))
                self.assertEqual(len(files),3)
                for f in files:
                    self.assertIn(b"ftyp",f.read_bytes()[:24])
            finally:
                app.stop()
