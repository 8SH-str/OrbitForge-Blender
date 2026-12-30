# OrbitForge 3.7 · Blender video creation with optional Codex direction

[简体中文](README.md) · [Download current workspace](https://github.com/8SH-str/OrbitForge-Blender/archive/refs/heads/main.zip) · [Watch the six-second descent](docs/downhill.mp4)

![OrbitForge desktop with scene cards and a large shot preview](docs/workbench.png)

Select a scene card to replace the brief and example image. Click the preview to enlarge it, press Esc to return and use 播放成片 to play the finished video.

## Start here

**Codex 优化** sends the original brief to Codex for an editable Chinese rewrite. Editing the lower box selects that draft. Editing the upper box or clicking **改用原文** selects the original while keeping the draft. **采用此稿** selects it again. This optional rewrite uses Codex quota independently of the scene planning switch. Both texts are saved when you build a preview. Pausing switches to a 1080p preview with shadows and 4× MSAA on supported GPUs.

Use Windows, Blender 4.3.2, OpenGL 3.3 and Python 3.10+ with Tk. Extract the ZIP, run `python -m pip install -r requirements.txt` and open **工作台.cmd** or run `python easy.py`. Enter a brief, pick the orientation and duration, then click **打开实时预览**. Ctrl+drag to reframe, Ctrl+scroll to zoom and scrub the timeline. The live view simplifies lighting, weather and geometry. **我的项目** reopens the saved scene and framing offline.

Choose **生成视频** for a VRAM-based recommendation. Select **快速生成** (432p), **高清画质** (720p) or **极致画质** (1080p) and click **加入渲染队列** to snapshot the current composition. **任务队列** shows memory usage, progress and estimated frame time remaining. The queue runs serially after the window closes. Pause takes effect between frames. A failed job gets one CPU retry. Completion displays a short desktop alert. Reopen the workspace after restarting the computer to recover pending jobs.

The default root is `E:\OrbitForge` on Windows with drive E available, otherwise `~/OrbitForge`. Override it with `ORBITFORGE_HOME`. See Projects for saved scenes, Videos for completed renders and Queue for the database.

In **素材库** enter a description and press **Codex 生成**. This sends the description to Codex and uses quota. A trusted Blender script builds static props from validated primitive, transform and material data. Complex organic shapes may be approximate. The prompt, GLB, editable Blender file and thumbnail are stored under Library/Codex. Add a model to the open scene or start a turntable when no scene is open. Search by name, prompt, type or source. Renaming keeps the file path stable and deleted items remain in **回收站** until restored.

- **Optional Codex** uses the signed-in [Codex CLI](https://developers.openai.com/codex/cli/) for planning and catalog selection. The checkbox defaults on if the CLI is detected. It sends the brief and candidate names to Codex and consumes usage. A read-only CLI session returns constrained JSON. No model-generated code is run.
- **Rides** use procedural terrain, instanced vegetation, a simplified rider rig, weather presets and synthesized stereo effects. Motion approximates acceleration, steering and damping. No full-body physics or jump simulation. Resume an interrupted render with **继续 / 重试** in the queue. Frames with missing or invalid PNG headers/trailers are regenerated. Keep the project unchanged.
- **Object turntables** can use Codex to pick a compatible glTF from the Poly Haven catalog. Other environments use fixed templates. Without Codex, scene selection runs locally and studio uses the built-in ribbon. The app cannot invent arbitrary new assets.
- **Assets** come from [Poly Haven](https://polyhaven.com/our-api) under [CC0](https://polyhaven.com/license). First use of a ride requires network access even in local mode. See sources.json inside the job folder. Set ORBITFORGE_CACHE to move the default Library/PolyHaven directory. Tests that specify a cache may download missing assets.

## 3.7 Long videos and overnight rendering

Select **长视频 / 自定义** for a duration from one second to three hours. The editor previews the first 30 seconds. Reinstall dependencies after upgrading for the FFmpeg encoder. Each 30-second batch runs in a separate Blender process. A ride uses one global trajectory, overlapping forest cells and one continuous audio track. Optional Codex planning controls speed and bends along the route. Other scenes stretch one shot over the selected time. For a long ride, `final.blend` contains the first section.

Verified batches replace temporary PNGs. The app removes intermediate clips after decoding and checking the final frame count. Keep the job directory in place and reopen the desktop after an interruption. Pause takes effect after a frame or encoding step. Free space below 1 GB requests a pause.

Select **生成视频** then **睡前渲染** to inhibit idle sleep on Windows. Keep the computer plugged in and ventilated. Monitoring uses the first NVIDIA card if readable. At 85°C it waits after the current frame and resumes at or below 75°C. If telemetry disappears during cooldown, the app pauses after three missed readings.

Shutdown is off by default and requires a second confirmation. Save other work before opting in. Cancel in the queue or during the 60-second countdown. New jobs, pauses, failures or retries cancel the previous request. Rebooting never re-arms shutdown.

## Edit a saved scene

- **3.4** Click a mesh, drag to move, scroll to resize or right-click to replace it. Shift+drag to orbit for inspection and press Esc to return to the shot. Ctrl+Z undoes scene edits. **发送修改** sends your request, the selected name and environment settings to Codex for a constrained edit and consumes quota. The manual controls also work offline.
- **3.5** Use **＋ 导入** for trusted static GLB, glTF, FBX, OBJ, STL or BLEND files. Keep external dependencies in place. Search, favorite or inspect a model, then drag it from the shelf into the shot. Drop a texture on a mesh or an environment onto the scene. Imports are normalized and deduplicated. Projects and queued renders keep independent asset copies.
- **3.6** Choose a look, time and weather in the right panel. Check full materials, depth of field, light shafts and motion blur with **成片单帧**. This renders the current frame in Blender. Right-click the button to pick a quality level.

## Advanced workspace

Click **高级工作台** for the original offline batch queue with four scene templates, model import and silent MP4 output.

| Car showroom | Waterfront gallery | Forest road |
| :---: | :---: | :---: |
| ![Coupe](docs/car.png) | ![Arches](docs/gallery.png) | ![Pines](docs/forest.png) |
| orbit, dolly, crane | dolly, pov, crane | pov, dolly, crane |

## Desktop queue and offline text control

The Chinese desktop app requires Python 3.10+ with Tk. Click 高级工作台 or run `python studio.py`. Locate Blender using 浏览. Select a card and click 当前设置入队 to queue a shot, or write one prompt per line and click 识别描述并加入队列. Check the results, then click 开始渲染. Each batch has its own folder, per-job logs and numbered output directories. 停止 interrupts the current job and may leave temporary files. Completed jobs stay on disk.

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

Run `python -m unittest -v` with Python 3.10+ and set `BLENDER_EXE` to include the Blender integration test. Set `ORBIT_GUI_TEST=1` and `ORBIT_MODEL_TEST=1` on a graphical desktop to include GUI and mesh tests. Point `ORBITFORGE_CACHE` to a populated Poly Haven cache. For [bug reports](https://github.com/8SH-str/OrbitForge-Blender/issues), include your Blender version, operating system, model format, command and a minimal example you have permission to share. Remove private paths from logs.

Released under [GPL-3.0-or-later](LICENSE).
