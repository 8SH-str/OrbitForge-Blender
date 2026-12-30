# OrbitForge Studio · Blender camera animation and batch video renderer

[简体中文](README.md) · [Download v2.0.0](https://github.com/8SH-str/OrbitForge-Blender/releases/download/v2.0.0/OrbitForge-2.0.0.zip) · [12-second showreel](docs/showreel.mp4)

Render original procedural scenes or imported static models locally with Blender 4.3.2. Export silent H.264 MP4, a still PNG or an editable Blender scene.

| Car showroom | Waterfront gallery | Forest road |
| :---: | :---: | :---: |
| ![Coupe](docs/car.png) | ![Arches](docs/gallery.png) | ![Pines](docs/forest.png) |
| orbit, dolly, crane | dolly, pov, crane | pov, dolly, crane |

## Desktop queue and offline text control

The Chinese desktop app requires Python 3.10+ with Tk. Start **工作台.cmd** or run `python studio.py`. Locate Blender using 浏览. Select a card and click 当前设置入队 to queue a shot, or write one prompt per line and click 识别描述并加入队列. Check the results, then click 开始渲染. Each batch has its own folder, per-job logs and numbered output directories. 停止 interrupts the current job and may leave temporary files. Completed jobs stay on disk.

The offline TF-IDF nearest-neighbour classifier routes English and Chinese descriptions to four templates. Rules parse supported camera moves, three color palettes, numeric duration, size and frame rate. The app increments the seed for each line. Review predictions before rendering. Unsupported details may be ignored. Prompts cannot invent new scenes or models. POV follows a predefined camera path.

The CLI only needs Blender. Keep the Python files together. Explicit flags take priority over the prompt.

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --prompt "sunset forest road POV 6 seconds" --seed 7 --out ride
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --scene gallery --motion crane --blend --out arches
```

Use `--scene car|gallery|forest|studio` and `--motion auto` or a compatible motion from the table. The first listed move is the default. The seed changes the car starting angle, gallery surroundings or forest layout. Only studio and car orbit loop. Import, transparent PNGs, elevation and clay mode apply to studio only. For a full desktop test set `ORBIT_GUI_TEST=1` alongside `BLENDER_EXE` before running the tests.

## Model turntables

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
