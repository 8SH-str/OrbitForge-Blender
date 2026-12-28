# OrbitForge · Blender batch turntable renderer

[简体中文](README.md) · [Download v1.0.0](https://github.com/8SH-str/OrbitForge-Blender/releases/download/v1.0.0/OrbitForge-1.0.0.zip) · [Watch the MP4](ribbon.mp4)

Turn a folder of static models into looping 360° product videos, portrait clips or transparent PNG covers. OrbitForge frames each model across a full rotation, sets up a three-light studio and renders locally with Blender Python and Cycles. No add-ons, extra Python packages or external encoders are required.

![Procedural ribbon rotating in Blender](preview.gif)

## Start with a sample

Tested with [Blender 4.3.2](https://download.blender.org/release/Blender4.3/) on Windows. Extract the release ZIP. Drop [vase.obj](examples/vase.obj) onto **Render.cmd** for a landscape MP4, **竖屏视频.cmd** for a portrait MP4, or **透明封面.cmd** for a transparent square PNG. Double-click any launcher to try the built-in ribbon. If prompted, select your Blender executable.

Launchers also save editable Blender scenes under `renders/`. To run without a launcher, put Blender on PATH, open the extracted directory in a terminal and try a still first.

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- examples/vase.obj --still --theme porcelain --size 480x540 --samples 18 --out proof
```

| midnight | porcelain | ink |
| :---: | :---: | :---: |
| ![Blue vase](examples/midnight.png) | ![Peach vase](examples/porcelain.png) | ![Violet vase](examples/ink.png) |

## Render a batch

Place your models after the separator. Use distinct file stems and keep texture and material sidecars with their models.

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- chair.glb lamp.stl --size 1080x1920 --fps 30 --seconds 8 --blend --out vertical
```

| Options | Effect |
| --- | --- |
| `--size 1280x720 --fps 24 --seconds 6` | Defaults to 144 frames of silent H.264 MP4. The repeated endpoint is excluded for a clean loop. Use even dimensions. |
| `--elevation 27`, `--reverse` | Choose a camera angle from 0 to 89 degrees or reverse the turntable. |
| `--theme midnight`, `--clay` | Choose a studio theme. Add clay mode to replace imported materials. |
| `--samples 12`, `--device cpu` | Raise samples to reduce noise. Force CPU if GPU autodetection or rendering fails. |
| `--still`, `--transparent` | Render the first frame as PNG. Transparency removes the studio floor and requires still mode. |
| `--blend` | Include an editable scene for each model. |
| `--out renders` | Select the output directory. Existing files stop the batch by default. |
| `--skip-existing` | Skip models with all requested files present and nonempty. This does not check settings or resume partial frames. |
| `--overwrite` | Replace same-name outputs. Mutually exclusive with skipping. |

Designed for trusted static GLB, glTF, OBJ and STL meshes. Imported cameras and lights are hidden and object animation is cleared. Rigs, deformation and instancing may affect framing. Blender 5.x is untested.

## Contributing

Run `python -m unittest -v` with Python 3.10+ and set `BLENDER_EXE` to include the Blender integration test. For [bug reports](https://github.com/8SH-str/OrbitForge-Blender/issues), include your Blender version, operating system, model format, command and a minimal example you have permission to share. Remove private paths from logs.

Released under [GPL-3.0-or-later](LICENSE).
