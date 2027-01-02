"""Run with python -m unittest -v. Set BLENDER_EXE to enable render tests."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import orbitforge as app


class Arguments(unittest.TestCase):
    def reject(self, *args):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            app.options(args)

    def test_nonfinite_camera_settings_fail_during_preflight(self):
        for option in ("--pitch", "--exposure"):
            for value in ("nan", "inf", "-inf", "1e999"):
                with self.subTest(option=option, value=value):
                    self.reject("--dry-run", f"{option}={value}")
        args = app.options(["--pitch=-4.5", "--exposure=0.25"])
        self.assertEqual((args.pitch, args.exposure), (-4.5, 0.25))

    def test_dangling_output_link_is_not_free_space(self):
        with tempfile.TemporaryDirectory() as folder:
            link = Path(folder) / "ribbon.blend"
            try:
                link.symlink_to("missing.blend")
            except (OSError, NotImplementedError) as exc:
                self.skipTest(str(exc))
            for mode in ([], ["--skip-existing"]):
                args = app.options(["--out", folder, "--blend", "--dry-run", *mode])
                with self.assertRaises(FileExistsError):
                    app.main(args)
            self.assertTrue(link.is_symlink())

    def test_late_conflict_stops_before_blender(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = [Path(folder) / name for name in ("a.obj", "b.obj")]
            a.touch()
            b.touch()
            b.with_suffix(".blend").write_bytes(b"existing")
            args = app.options([str(a), str(b), "--out", folder, "--blend", "--skip-existing"])
            with self.assertRaisesRegex(FileExistsError, "output exists for b"):
                app.main(args)
            self.assertFalse(a.with_suffix(".mp4").exists())
            self.assertEqual(b.with_suffix(".blend").read_bytes(), b"existing")

    def test_preview_creates_nothing_and_respects_skip(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "preview"
            args = app.options(["--dry-run", "--out", str(out), "--still", "--blend", "--skip-existing"])
            log = StringIO()
            with redirect_stdout(log):
                app.main(args)
            self.assertFalse(out.exists())
            self.assertIn("ribbon.png", log.getvalue())
            self.assertIn("ribbon.blend", log.getvalue())
            out.mkdir()
            (out / "ribbon.png").write_bytes(b"old")
            with self.assertRaises(FileExistsError):
                app.main(args)
            (out / "ribbon.blend").write_bytes(b"old")
            with redirect_stdout(log):
                app.main(args)
            self.assertIn("Planned renders: 0", log.getvalue())

    def test_overwrite_cannot_replace_directories(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ribbon.mp4").mkdir()
            with self.assertRaises(IsADirectoryError):
                app.main(app.options(["--out", d, "--overwrite"]))

    def test_preview_rejects_file_above_missing_output(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = Path(d) / "file"
            blocker.write_text("keep")
            out = blocker / "missing" / "renders"
            with self.assertRaises(NotADirectoryError):
                app.main(app.options(["--out", str(out), "--dry-run"]))
            self.assertEqual(blocker.read_text(), "keep")

    def test_loop_length(self):
        self.assertEqual(app.options([]).frames, 144)
        self.assertEqual(app.options(["--seconds", "2.5", "--fps", "30"]).frames, 75)

    def test_pasted_dimensions(self):
        for size in ("１０８０Ｘ１９２０", "1080 * 1920", "1080＊1920"):
            dims = app.options(["--size", size])
            self.assertEqual((dims.width, dims.height), (1080, 1920))
        self.reject("--size", "1081*1920")
        a = app.options(["--size", "1080 × 1920"])
        self.assertEqual((a.width, a.height), (1080, 1920))
        self.reject("--size", "1081×1920")

    def test_portrait(self):
        a = app.options(["--size", "720x1280"])
        self.assertEqual((a.width, a.height), (720, 1280))

    def test_invalid_options(self):
        for size in ("1921x1080", "1x2", "0x720", "800x", "99999x720"):
            self.reject("--size", size)
        for value in ("0", "nan", "inf", "0.001"):
            self.reject("--seconds", value)
        self.reject("--fps", "0")
        self.reject("--samples", "-1")
        self.reject("--theme", "unknown")
        self.reject("--transparent")
        self.reject("--skip-existing", "--overwrite")
        self.reject("missing.obj")

    def test_duplicate_names(self):
        with tempfile.TemporaryDirectory() as d:
            files = [Path(d)/name for name in ("item.obj", "ITEM.glb")]
            for f in files:
                f.touch()
            self.reject(*map(str, files))


@unittest.skipUnless(os.getenv("BLENDER_EXE"), "set BLENDER_EXE for integration tests")
class Render(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.environ["BLENDER_EXE"]
            script = str(Path(app.__file__).resolve())
            base = [exe, "-b", "--factory-startup", "--python-exit-code", "1"]

            def run(*args, success=True):
                proc = subprocess.run([*base, *args], cwd=d, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, timeout=240)
                self.assertEqual(proc.returncode == 0, success, proc.stdout[-2000:])

            run("--python-expr", """
import bpy, os
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
bpy.ops.mesh.primitive_cube_add(location=(3, 0, -5))
bpy.ops.export_scene.gltf(filepath=os.path.abspath("a.glb"))
bpy.ops.export_scene.gltf(filepath=os.path.abspath("b.gltf"), export_format="GLTF_SEPARATE")
bpy.ops.wm.obj_export(filepath=os.path.abspath("c.obj"))
bpy.ops.wm.stl_export(filepath=os.path.abspath("d.stl"))
""")
            cmd = ["-P", script, "--", "--size", "96x128", "--samples", "1",
                   "--fps", "4", "--seconds", "1", "--device", "cpu"]
            out = Path(d)/"renders"
            run(*cmd, "--still", "--transparent", "--clay", "a.glb", "b.gltf", "c.obj", "d.stl")
            for name in "abcd":
                data = (out/f"{name}.png").read_bytes()
                self.assertEqual(struct.unpack(">II", data[16:24]), (96, 128))
                self.assertEqual(data[25], 6)  # PNG truecolor with alpha
            run(*cmd, "--blend", "--reverse")
            self.assertIn(b"ftyp", (out/"ribbon.mp4").read_bytes()[:24])
            self.assertTrue((out/"ribbon.blend").is_file())
            before = (out/"ribbon.mp4").read_bytes()
            run(*cmd, success=False)
            run(*cmd, "--blend", "--skip-existing")
            self.assertEqual(before, (out/"ribbon.mp4").read_bytes())
            run(str(out/"ribbon.blend"), "--python-expr", """
import bpy, math
s = bpy.context.scene
assert s.frame_end == 4
for i in range(1, 6):
    s.frame_set(i)
    assert abs(s.objects["Turntable"].rotation_euler.z + (i-1)*math.pi/2) < 1e-5
""")


if __name__ == "__main__":
    unittest.main()
