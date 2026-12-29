# OrbitForge · Blender 3D 模型转台动画与批量视频渲染

**[下载 v1.0.0 启动器与源码](https://github.com/8SH-str/OrbitForge-Blender/releases/download/v1.0.0/OrbitForge-1.0.0.zip) · [English guide](README.en.md) · [示例视频](ribbon.mp4) · [反馈问题](https://github.com/8SH-str/OrbitForge-Blender/issues)**

把 GLB、glTF、OBJ 或 STL 模型拖到启动器上，自动完成取景、布光和 360° 旋转，导出循环 MP4、透明背景 PNG 和可编辑的 Blender 工程。适合制作电商产品展示、3D 打印模型预览、竖屏短视频和作品集动图素材。

**Batch render 360° product turntable videos and transparent PNGs with Blender Python and Cycles.** No add-ons or external Python packages required.

![Blender 自动生成的 360 度产品展示动画 / Procedural turntable loop](preview.gif)

## Windows 快速开始

1. 准备 [Blender 4.3.2](https://download.blender.org/release/Blender4.3/)，下载上面的 ZIP 并完整解压。
2. 将一个或多个模型拖到下表中的启动器上。初次试用可以拖入随包附带的 [花瓶模型](examples/vase.obj)，也可以直接双击启动器渲染上方的环形雕塑。
3. 如果弹出文件选择窗口，选择 `blender.exe`。等窗口显示“已完成”后打开对应目录。每个模型都会额外保存一份 `.blend` 工程。

| 想得到的文件 | 拖到这个启动器 | 默认保存位置 |
| --- | --- | --- |
| 横屏展示视频 · 1280×720 | `Render.cmd` | `renders/` |
| 竖屏短视频 · 1080×1920 | `竖屏视频.cmd` | `renders/vertical/` |
| 透明背景封面 · 1080×1080 | `透明封面.cmd` | `renders/covers/` |

默认视频为 6 秒、24 fps、无声 H.264 MP4。模型在第 1 帧到第 145 帧匀速转一圈，只输出前 144 帧，循环播放时起点不会多停一帧。

## 同一模型的三种主题效果

| midnight · 深蓝 | porcelain · 暖白 | ink · 紫色 |
| :---: | :---: | :---: |
| ![深蓝背景的花瓶](examples/midnight.png) | ![暖白背景的花瓶](examples/porcelain.png) | ![紫色花瓶](examples/ink.png) |

在解压目录打开 PowerShell，运行下面的命令即可复现中间的花瓶。自带材质的模型默认保留原有材质，添加 `--clay` 即可改用主题配色。

```powershell
.\Render.cmd examples/vase.obj --theme porcelain --still --size 480x540 --samples 18 --out proof
```

## 常用操作

在解压目录中打开终端。下列命令假定可以直接运行 `blender`。Windows 用户也可以把 `blender` 到 `--` 这段替换成 `.\Render.cmd`，启动器会自动添加 `--blend`。

**先检查构图**，输出一张浅色背景的 PNG。

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --still --theme porcelain --size 800x800 --out proof
```

**为两个模型生成竖屏短视频**，每条 8 秒，保留工程。

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- "chair.glb" "vase.obj" --size 1080x1920 --seconds 8 --fps 30 --blend --out vertical
```

**给 STL 模型统一上色**，从较高角度反向旋转。

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- sample.stl --theme ink --clay --elevation 45 --reverse
```

| 参数 / Option | 默认 / Default | 用途 / Purpose |
| --- | --- | --- |
| 模型路径 / Paths | 内置示例 | GLB、glTF、OBJ、STL。批量输入文件名需不同，保留配套贴图和材质文件 |
| `--size` | 1280x720 | 宽和高都用 64 至 8192 范围内的偶数。极端尺寸需考虑编码器及显存限制 |
| `--seconds`, `--fps` | 6, 24 | 时长乘帧率后四舍至最接近的整数帧，至少两帧 |
| `--theme` | midnight | midnight 深蓝、porcelain 暖白、ink 紫色 |
| `--clay` | 关闭 | 用主题材质替换导入材质，仅影响当前渲染场景 |
| `--samples` | 12 | 提高采样数可减少噪点，示例 MP4 使用 16 |
| `--elevation` | 27 | 相机俯角，范围 0 至 89 度 |
| `--reverse` | 关闭 | 反转旋转方向 |
| `--device` | auto | 优先尝试可用的 GPU。遇到驱动或显存问题请用 `--device cpu` |
| `--still` | 关闭 | 仅渲染首帧 PNG |
| `--blend` | 命令行关闭，启动器开启 | 另存可编辑的动画工程 |
| `--out` | renders | 指定输出目录 |
| `--transparent` | 关闭 | 配合 `--still` 移除背景和地面，输出 RGBA PNG |
| `--dry-run` | 关闭 | 用 `python orbitforge.py -- --dry-run --still --blend --out preview` 预览输出路径和冲突。无需 Blender，不创建目录，不验证模型能否导入 |
| `--skip-existing` | 关闭 | 跳过输出完整的模型。整批渲染前先检查文件冲突，若同名输出仅有一部分会中止，不能与覆盖模式同时使用 |
| `--overwrite` | 关闭 | 允许覆盖同名输出。默认遇到冲突停止，先前完成的文件保留 |

## 常见问题

- **任务被中断了？** 在原命令末尾加上 `--skip-existing`，跳过已有完整输出的模型。未完成的视频会从第一帧开始。该选项只检查文件存在且非空，修改参数后请换用新目录。
- **同名文件冲突？** 默认保留原文件。换一个 `--out` 目录最简单。只想重新生成部分模型时，可以单独指定文件。
- **想做透明背景视频？** 本工具的 MP4 不支持透明通道，`--transparent` 只能配合 `--still` 输出 PNG。
- **找不到 Blender？** 可在 PowerShell 设置 `$env:BLENDER_EXE = 'D:\Blender\blender.exe'`，路径换成自己的，再运行启动器。

## 范围与测试 / Scope and tests

面向静态网格。请使用可信模型，保留外部资源的相对位置。脚本隐藏模型自带的灯和相机、清除对象动画，并按网格包围盒取景。骨骼动作、形态键、实例和程序化变形可能导致取景偏差。未验证 Blender 5.x。

Designed for static meshes. Keep textures and sidecar files alongside trusted inputs. Imported cameras and lights are hidden, and object animation is cleared. Framing uses mesh bounds, so rigs, instances and deformation can produce unexpected results. Blender 5.x is untested.

Run `python -m unittest -v` with Python 3.10+ for argument tests. Set `BLENDER_EXE` to include the integration test. It generates four model formats locally, renders portrait stills and a short movie, checks overwrite protection, and reopens the saved scene to verify frame timing.

## License

OrbitForge is licensed under [GPL-3.0-or-later](LICENSE). The ribbon example is generated entirely by the included script.
