"""Text editing and request routing. No real model calls, downloads or renders."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock

import copilot
import movie


class TextTests(unittest.TestCase):
    def test_rewrite_is_text_only(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            movie.write(folder/"brief.json",{"text":"输入"})
            with patch("copilot.call",return_value={"description":"  输出  "}) as call, \
                 patch("movie.prepare") as assets,patch("movie.subprocess.run") as process:
                movie.run(folder,"","rewrite",lambda _:None)
                self.assertIn("输入",call.call_args.args[0])
                self.assertEqual(json.loads((folder/"rewrite.json").read_bytes()),{"text":"输出"})
                process.assert_not_called()
                assets.assert_not_called()

    def test_invalid_replies(self):
        for value in ("  ","\0", "x"*4001):
            with patch("copilot.call",return_value={"description":value}):
                with self.assertRaises(ValueError):
                    copilot.rewrite("输入")
        with self.assertRaises(ValueError):
            copilot.rewrite("  ")

    def test_constrained_fields_still_checked(self):
        def reply(cmd,**kwargs):
            Path(cmd[cmd.index("-o")+1]).write_text('{"scene":"invalid"}')
            return Mock(returncode=0)
        with patch("copilot.shutil.which",return_value="codex"),patch("copilot.subprocess.run",side_effect=reply):
            with self.assertRaises(ValueError):
                copilot.call("",{"scene":["car"]})


@unittest.skipUnless(os.getenv("ORBIT_GUI_TEST"),"set ORBIT_GUI_TEST=1")
class EditorTests(unittest.TestCase):
    def setUp(self):
        import easy
        self.w=easy.tk.Tk()
        self.w.withdraw()
        self.addCleanup(self.w.destroy)
        self.app=easy.Easy(self.w)
        self.app.set_texts("原文")
        self.w.update()

    def respond(self,code):
        app=self.app
        with patch("easy.shutil.which",return_value="codex"),patch("easy.subprocess.Popen") as popen, \
             patch.object(self.w,"after",return_value=None):
            popen.return_value.poll.return_value=code
            popen.return_value.returncode=code
            app.optimize.invoke()
            self.assertEqual(app.mode,"rewrite")
            temp=app.status_file.parent
            if not code:
                movie.write(temp/"rewrite.json",{"text":"优化稿"})
            app.poll()
            self.assertFalse(temp.exists())
        self.w.update()

    def test_switch_edit_and_plan(self):
        app=self.app
        app.ai.set(True)
        self.respond(0)
        self.assertEqual(app.brief()["text"],"优化稿")
        app.swap.invoke()
        self.assertEqual(app.brief()["text"],"原文")
        app.draft.insert("end","已修改")
        self.w.update()
        self.assertEqual(app.brief()["text"],"优化稿已修改")
        with tempfile.TemporaryDirectory() as folder,patch.object(app,"ready",return_value=True), \
             patch.object(app,"start") as start,patch("movie.copilot.plan",return_value=movie.local("汽车")) as plan, \
             patch("movie.subprocess.run") as run:
            app.base.set(folder)
            app.try_shot()
            start.assert_called_once_with("layout")
            run.return_value.returncode=0
            movie.run(app.job,"","layout",lambda _:None)
            plan.assert_called_once_with("优化稿已修改",movie.CACHE)
            saved=json.loads((app.job/"brief.json").read_bytes())
            self.assertEqual(saved["original"],"原文")
            self.assertEqual(saved["draft"],saved["text"])
            self.assertTrue(saved["use_draft"])

    def test_stale_and_failed_drafts(self):
        app=self.app
        app.set_texts("原文","编辑中",True)
        app.desc.insert("end","2")
        self.w.update()
        self.assertEqual(app.brief()["text"],"原文2")
        app.swap.invoke()
        self.assertEqual(app.brief()["text"],"编辑中")
        self.respond(1)
        self.assertEqual(app.brief()["text"],"编辑中")
        app.clear()
        self.w.update()
        self.assertEqual(app.brief()["draft"],"")
        self.assertEqual(app.brief()["text"],"")
