"""Long jobs, protection and delivery tests. Never issue a real power command."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock

import changes
import dispatch
import library
import longform
import movie
import night


class LongTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=p=Path(tmp.name)
        for m in (patch.multiple(library,BASE=p,PROJECTS=p/"projects",VIDEOS=p/"videos"),
                  patch.object(dispatch,"BASE",p),patch.object(dispatch,"notify"),
                  patch.object(night,"shutdown"),patch.object(night,"countdown",return_value=False)):
            m.start()
            self.addCleanup(m.stop)
        library.setup()
        self.project=p/"projects"/"长镜头"
        self.project.mkdir()
        self.brief=dict(text="森林下坡",seconds=31,codex=False,vertical=False,quality="draft")
        movie.write(self.project/"brief.json",self.brief)

    @unittest.skipUnless(os.getenv("BLENDER_EXE") and os.getenv("ORBITFORGE_CACHE"),"Blender and cache")
    def test_blender_segment_boundary(self):
        exe=os.environ["BLENDER_EXE"]
        # Reduce integration runtime, keep the real 30s boundary and two Blender processes.
        config=movie.config
        with patch.object(movie,"config",side_effect=lambda *a:dict(config(*a),fps=1,width=128,height=72)):
            movie.run(self.project,exe,"layout",lambda _:None)
        edit=dict(dispatch.DEFAULT,ride=True,look=changes.look("snow"),objects={})
        uid,folder=dispatch.enqueue(self.project,exe,edit,"draft",library.VIDEOS,launch=False)
        cfg=json.loads((folder/"config.json").read_bytes())
        cfg.update(width=128,height=72,samples=1)
        movie.write(folder/"config.json",cfg)
        try:
            dispatch.execute(dispatch.rows()[0])
        except Exception as e:
            self.fail(str(e)+"\n"+(folder/"render.log").read_bytes()[-1800:].decode("utf8","replace"))
        self.assertEqual(dispatch.rows()[0]["state"],"done")
        self.assertEqual(json.loads((folder/"ride.json").read_bytes())["frames"],31)
        self.assertFalse(any((folder/"frames").glob("frame*.png")))
        self.assertFalse(any((folder/"segments").glob("*.mp4")))
        self.assertTrue((folder/"ride.wav").is_file())
        self.assertTrue((folder/"ride.mp4").is_file())

    def test_duration(self):
        from workspace import parse_duration
        for s in [1,6,30,31,60,300,600,1800,3600,10800]:
            cfg=movie.config(movie.local("森林"),s,False,"normal")
            cuts=list(longform.parts(s,cfg["fps"]))
            self.assertEqual(cuts[0][0],1)
            self.assertEqual(cuts[-1][1],s*24)
            self.assertEqual(len(cuts),(s+29)//30)
            self.assertTrue(all(a[1]+1==b[0] for a,b in zip(cuts,cuts[1:])))
        self.assertEqual(parse_duration(["2","13","47"]),8027)
        for args in [(0,0,0),(0,60,0),(0,4,60),(3,0,1),(-1,0,0)]:
            with self.assertRaises(ValueError):
                parse_duration(args)

    def test_route_planning(self):
        import copilot
        with patch("copilot.catalog",return_value={}),patch("copilot.call") as call:
            copilot.plan("连续下坡",self.root,600)
        prompt,fields=call.call_args.args
        self.assertIn("600",prompt)
        for i in range(5):
            self.assertIn("fast",fields[f"pace_{i}"])
            self.assertIn("wide",fields[f"bend_{i}"])

    def test_recover_and_join_24fps(self):
        from PIL import Image
        cfg=dict(scene="car",seconds=31,fps=24)
        root=self.root
        movie.write(root/"config.json",cfg)
        (root/"frames").mkdir()
        # Two flat colors identify the exact cut independently of the codec.
        first=root/"red.png"
        second=root/"green.png"
        Image.new("RGB",(64,64),"red").save(first)
        Image.new("RGB",(64,64),"lime").save(second)
        called=[]
        def render(a,b):
            called.append((a,b))
            if len(called)==2:
                raise night.Paused()
            for n in range(a,b+1):
                (root/"frames"/f"frame{n:06d}.png").write_bytes((first if a==1 else second).read_bytes())
        with self.assertRaises(night.Paused):
            longform.encode(root,cfg,render,Mock(),Mock())
        self.assertTrue((root/"segments"/"part0000.mp4").exists())
        self.assertFalse(any((root/"frames").iterdir()))
        final=longform.encode(root,cfg,render,Mock(),Mock())
        self.assertEqual(called,[(1,720),(721,744),(721,744)])
        pixels=longform.command(root,"-i",final,"-vf","scale=1:1","-pix_fmt","rgb24","-f","rawvideo","-")
        self.assertEqual(len(pixels),744*3)
        self.assertGreater(pixels[719*3],220)
        self.assertGreater(pixels[720*3+1],220)
        self.assertTrue(longform.cached(final,longform.fingerprint(root/"config.json")))
        final.write_bytes(b"bad")
        self.assertFalse(longform.cached(final,longform.fingerprint(root/"config.json")))

    def test_heat_and_disk(self):
        report=Mock()
        guard=night.Guard(self.root,report)
        with patch("night.temperature",side_effect=[86,79,75]),patch("night.free",return_value=9*night.GIB):
            for state in [True,True,False]:
                guard.sample()
                self.assertEqual(guard.hot.exists(),state)
        with patch("night.free",return_value=1000):
            guard.sample()
        with self.assertRaises(night.Paused):
            guard.check()
        self.assertIn("空间",guard.reason)

    def test_thermal_sensor_fails_while_hot(self):
        guard=night.Guard(self.root,Mock())
        with patch("night.free",return_value=10*night.GIB),patch("night.temperature",side_effect=[90,None,None,None]):
            for i in range(4):
                guard.sample()
        self.assertTrue(guard.pause.exists())

    @unittest.skipUnless(os.name=="nt","Windows")
    def test_awake_restores_power_request(self):
        with patch("night.ctypes.windll.kernel32.SetThreadExecutionState") as fn:
            with self.assertRaises(ValueError),night.awake(True):
                raise ValueError
            self.assertEqual([c.args[0] for c in fn.call_args_list],[0x80000001,0x80000000])

    def job(self):
        movie.write(self.project/"config.json",dict(scene="car",seconds=1,fps=24,width=1280,height=720))
        (self.project/"scene.blend").write_bytes(b"input")
        with patch("dispatch.gpu",return_value=None),patch("night.free",return_value=10*night.GIB):
            uid,_=dispatch.enqueue(self.project,"blender",dispatch.DEFAULT,"draft",library.VIDEOS,launch=False)
        self.assertIsNone(dispatch.armed())
        with dispatch.db() as c:
            c.execute("INSERT INTO poweroff VALUES(?)",(uid,))
        return uid

    def test_shutdown_requires_confirmation_and_recheck(self):
        uid=self.job()
        dispatch.update(uid,state="done")
        dispatch.watch(uid)
        night.countdown.assert_called_once()
        night.shutdown.assert_not_called()
        self.assertIsNone(dispatch.armed())
        uid=self.job()
        dispatch.update(uid,state="done")
        night.countdown.side_effect=lambda valid: (dispatch.disarm() or True)
        dispatch.watch(uid)
        night.shutdown.assert_not_called()
        uid=self.job()
        dispatch.update(uid,state="done")
        night.countdown.side_effect=lambda valid: valid()
        dispatch.watch(uid)
        night.shutdown.assert_called_once()
        self.assertIsNone(dispatch.armed())

    def test_failed_or_paused_disarms(self):
        uid=self.job()
        dispatch.control(uid,"pause",launch=False)
        self.assertIsNone(dispatch.armed())
        uid=self.job()
        dispatch.update(uid,state="failed")
        dispatch.watch(uid)
        self.assertIsNone(dispatch.armed())
        night.shutdown.assert_not_called()

    def test_queued_night_and_new_submission(self):
        self.job()
        with patch("dispatch.gpu",return_value=None),patch("night.free",return_value=10*night.GIB):
            uid,folder=dispatch.enqueue(self.project,"blender",dispatch.DEFAULT,"draft",library.VIDEOS,
                                        launch=False,bedtime=True)
        self.assertIsNone(dispatch.armed())
        self.assertTrue(json.loads((folder/"config.json").read_bytes())["bedtime"])
        self.assertTrue(dispatch.pending_night())
        dispatch.control(uid,"pause",launch=False)
        self.assertFalse(dispatch.pending_night())

    def test_disk_preflight_preserves_queue(self):
        self.job()
        with patch("night.free",return_value=1),patch("dispatch.gpu",return_value=None):
            with self.assertRaisesRegex(ValueError,"磁盘空间不足"):
                dispatch.enqueue(self.project,"blender",dispatch.DEFAULT,"high",library.VIDEOS,launch=False)
        self.assertEqual(len(dispatch.rows()),1)

    @unittest.skipUnless(os.getenv("ORBIT_GUI_TEST"),"graphical desktop")
    def test_simple_dialogs(self):
        from easy import Easy,tk
        from controls import Button,Toggle
        w=tk.Tk()
        w.attributes("-alpha",0)
        self.addCleanup(w.destroy)
        errors=[]
        w.report_callback_exception=lambda *e:errors.append(e)
        app=Easy(w)
        w.update()
        app.length_btn.invoke()
        w.update()
        win=w.grab_current()
        entries=[e for row in win.winfo_children() for e in row.winfo_children() if isinstance(e,tk.Entry)]
        for e,v in zip(entries,["0","10","3"]):
            e.delete(0,"end")
            e.insert(0,v)
        next(b for b in win.winfo_children() if isinstance(b,Button)).invoke()
        self.assertEqual(app.duration.get(),603)
        app.job=self.project
        movie.write(app.job/"config.json",dict(scene="ride"))
        (app.job/"scene.blend").touch()
        with patch.object(app,"submit_job") as submit,patch("night.free",return_value=50*night.GIB):
            app.quality_picker()
            w.update()
            win=w.grab_current()
            switches=[b for row in win.winfo_children() for b in row.winfo_children() if isinstance(b,Toggle)]
            self.assertFalse(any(b.var.get() for b in switches))
            self.assertEqual(str(switches[1]["state"]),"disabled")
            switches[0].invoke()
            start=next(b for b in win.winfo_children() if isinstance(b,Button))
            if os.name=="nt":
                switches[1].invoke()
                with patch("workspace.messagebox.askyesno",return_value=False):
                    start.invoke()
                submit.assert_not_called()
                switches[1].invoke()
            start.invoke()
            submit.assert_called_once_with(True,False)
        app.queue_panel()
        w.update()
        app.queue_window.destroy()
        self.assertFalse(errors,errors)
