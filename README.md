# OrbitForge 3.7 · 一句话制作 Blender 视频

**[下载新版工作台与源码](https://github.com/8SH-str/OrbitForge-Blender/archive/refs/heads/main.zip) · [看 6 秒林间下坡](docs/downhill.mp4) · [English](README.en.md) · [反馈](https://github.com/8SH-str/OrbitForge-Blender/issues)**

![OrbitForge 新手工作台，左侧输入描述，中间预览，右侧管理场景](docs/workbench.png)

## 第一次使用

1. Windows 上准备 [Blender 4.3.2](https://download.blender.org/release/Blender4.3/)、支持 OpenGL 3.3 的显卡和带 Tkinter 的 Python 3.10+。解压 ZIP，在目录中运行一次 `python -m pip install -r requirements.txt`。双击 **工作台.cmd**，如有提示，选择 `blender.exe`。
2. 在 **你的描述** 输入想法，点 **Codex 优化**。下方的 **优化描述** 可直接编辑，修改后自动采用。点 **改用原文** 可保留稿件并切换回原文。修改上方原文也会切回原文，点 **采用此稿** 可重新选择下方文字。优化只发送原文，不启动 Blender。即使关闭智能选景，主动点击优化仍会使用 Codex 额度。也可以跳过优化。
3. 选画面方向和时长，点 **打开实时预览**。第一次需要准备三维场景。拖动时间轴看不同位置，点 **放大** 检查细节。默认 **自动高清** 会在停止操作后切到 1080p，也可以切到 **实时流畅**。
4. 选好时间点，点 **成片单帧** 用 Blender 渲染当前帧，右键可指定画质。单帧会消耗算力，但不会启动整段视频任务。
5. 满意后点 **生成视频**，选择 **快速生成**、**高清画质** 或 **极致画质**，再点 **加入渲染队列**。任务保存提交时的构图和素材，之后的编辑不会改变已排队的视频。

## 3.7 长视频与睡前渲染

1. 在 **视频时长** 点 **长视频 / 自定义**，选 1、5、10、30 分钟，或输入时、分、秒。工作台支持 1 秒至 3 小时。超过 30 秒时，实时预览和成片单帧只覆盖开头 30 秒。
2. 点 **生成视频**，选择画质。确认窗口显示总时长、段数、显卡温度和预计磁盘用量。升级后请先运行一次 `python -m pip install -r requirements.txt` 安装长视频编码组件。
3. 在 Windows 上打开 **睡前渲染**，点 **开始睡前渲染**。关闭工作台后队列继续运行，程序临时阻止系统空闲睡眠。请接通电源，保持通风。手动休眠、关机或系统更新仍会打断任务。
4. **本次队列全部成功后关机** 默认关闭。开启并二次确认前请保存其他工作。可以在任务队列取消，也可在最后 60 秒倒计时中取消。新增任务、暂停、失败或重试会取消先前的关机安排。重启工作台能恢复中断的渲染，断电重启后不会恢复关机指令。

长视频按 30 秒切分，尾段保留实际时长。每段单独启动 Blender，释放上一段的渲染资源。骑行使用一条连续轨迹和完整音轨，沿途分批加载相邻林区。开启 Codex 智能选景时可规划沿途速度和弯道变化。其他场景把同一段镜头运动铺满所选时长。长骑行的 `final.blend` 保存首段，后续场景按任务内的轨迹和素材重建。

分段视频通过解码和帧数检查后清理对应 PNG，合成的 MP4 校验通过后再清理临时视频段。暂停会等待当前帧或编码步骤完成。中断后重新打开工作台，已暂停的任务点 **继续 / 重试**。请保留任务目录及素材。空间为估算值，剩余不足 1 GB 时请求暂停。

温度由 `nvidia-smi` 提供，仅读取第一张 NVIDIA 显卡。达到 85°C 会在当前帧结束后等待降温，降至 75°C 或以下继续。读不到温度时不提供自动温控。如果降温期间连续三次无法读取温度，任务暂停，需手动检查。温控使用软件轮询，无法保证显卡不越过阈值。

## 在预览里继续改

- **3.4 场景编辑**　左侧输入修改要求，点 **发送修改** 或按 Ctrl+Enter。比如“只把选中的物体缩小一点，改成金属”。这会把要求、选中物体名称和当前环境设置发送给 Codex，使用相应额度。支持构图、亮度、环境、材质和物体位置等限定调整。也可以全程手动操作。
- 点画面选中物体，拖动移动，滚轮缩放，右键替换或移除。Ctrl+拖动调整构图，Ctrl+滚轮调整镜头远近。Shift+拖动临时环视，Esc 回到拍摄视角。项目自动保存，Ctrl+Z 撤销场景修改。小屏幕可用 **助手**、**场景管理** 和 **素材栏** 展开或收起面板。
- **3.5 素材复用**　点底部 **＋ 导入** 添加可信的 GLB、glTF、FBX、OBJ、STL 或 BLEND 静态模型。外部贴图和配套文件请保留相对路径。导入时整理尺寸并检查重复文件。打开 **全部素材** 搜索、收藏、旋转查看模型，拖进画面添加。把贴图拖到物体上更换表面，拖入环境光切换天空。项目会保留自己的素材副本。
- **3.6 光影与天气**　在右侧调整时段、太阳方向、雾气、风力，切换自然写实、电影质感、运动相机、清新通透和暗调氛围。植被变化取决于场景。实时预览简化了光照、几何和天气。请用 **成片单帧** 判断完整贴图、景深、体积光和运动模糊。

## 在素材库里生成模型

1. 打开 **素材库**，输入一个物品的外形、颜色和材质，点击 **Codex 生成**。需要本地已登录的 Codex CLI 和 Blender，会发送模型描述并使用 Codex 额度。
2. 完成后会自动选中新模型。可加入当前场景，未打开场景时可用转台预览，或点 **打开文件夹** 获取 GLB、可编辑的 Blender 工程和缩略图。生成模型不会自动生成视频。
3. 搜索框支持名称、生成描述、类型和来源。可改名、删除或在 **回收站** 中恢复。改名只改变显示名。回收站保留文件并占用磁盘空间。

Codex 将物体拆分为几何部件并指定位置、尺寸、颜色和材质。本机脚本检查数据后搭建静态网格，不执行模型生成的代码。适合道具、家具和摆件。复杂曲面、人物和精细雕刻可能失真。模型和原始描述默认保存在 `E:\OrbitForge\Library\Codex`。使用模型后项目会保留独立的 GLB 副本。

## 项目和本地素材库

- **我的项目** 可双击打开已保存的场景和构图。打开旧项目无需联网、重新选景或渲染。修改描述、画面方向或时长要重新建立预览。
- Windows 有 E 盘时默认根目录为 `E:\OrbitForge`，其他情况使用用户目录下的 `OrbitForge`。可用 `ORBITFORGE_HOME` 指定根目录。项目保存在 `Projects`，成片默认保存在 `Videos`，队列和使用记录在 `Queue`。
- **素材库** 列出模型、贴图、环境光、占用空间和使用项目数。再次选中相同素材时会校验文件，只下载缺失或损坏的文件。旧版缓存可复制到 `Library\PolyHaven`，也可设置 `ORBITFORGE_CACHE` 指向已有缓存。

## 后台生成

通过 NVIDIA 显存余量自动推荐画质，三档横屏分别为 768×432、1280×720 和 1920×1080，竖屏交换宽高。可手动选档。显存紧张时会减少采样或使用 CPU。显存读数来自 `nvidia-smi` 报告的第一张卡，无法读取时默认推荐高清画质。

**任务队列** 按提交顺序逐个运行。开始出帧后显示剩余时间估计，合成时间另计。点 **暂停** 会等当前帧写完，再点 **继续 / 重试** 可保留完整帧。退出工作台后后台队列仍会运行，完成时弹出桌面提示。请保持电脑开机。重启后再打开工作台可恢复未完成的任务。

渲染失败会自动用 CPU 重试一次，仍失败可查看任务文件夹的 `render.log`。不要修改排队工程和帧目录。可以在队列中播放成片或打开文件夹。骑行输出 `ride.mp4` 和 `ride.wav`，其他场景输出 `video.mp4`。三维工程为 `final.blend`，长骑行仅含首段。项目、快照和中间帧需要额外磁盘空间。

### Codex 与本地模式

- 如需 Codex 协助，安装并登录 [Codex CLI](https://developers.openai.com/codex/cli/)，确保终端能执行 `codex login status`。检测到 CLI 后默认勾选，可手动关闭。使用会占用相应额度，并向 Codex 发送描述和候选素材名称。程序从临时目录以只读方式请求结构化参数，不执行模型返回的代码。
- **骑行**会选用真实扫描素材与程序化地形，组合泥路、树木、植被、天空和天气。预设包括日光、雾、夕阳、雨、雪。风声、胎噪根据速度和路面生成。车辆和手臂为简化模型，运动使用坡度、曲率与阻尼近似，未模拟全身、跳台或碰撞求解。
- **物品展示**可让 Codex 从 Poly Haven 目录中选择一个匹配物品，例如“在摄影棚里旋转展示一只陶瓷花瓶”。仅支持带兼容 glTF 文件的模型。汽车、拱廊、风格化林道仍使用内置场景。实时预览由你检查构图和曝光，无法保证任意描述都能实现。
- **关闭 Codex** 可通过本地分类器选择场景。产品模式使用内置圆环。森林骑行首次仍需联网。若 Codex 连接失败，可以关闭勾选后重新预览。
- 模型、纹理和环境光来自 [Poly Haven](https://polyhaven.com/)，许可为 [CC0](https://polyhaven.com/license)。项目使用 [Poly Haven API](https://polyhaven.com/our-api)，下载来源保存在任务目录的 `sources.json`。未随安装包分发原始素材。

## 高级工作台

需要导入自己的模型、指定采样数或批量渲染时，点右上角 **高级工作台**。高级工作台保留四种离线模板，输出无声视频。

| 汽车展台 | 水岸拱廊 | 山林公路 |
| :---: | :---: | :---: |
| ![汽车环绕](docs/car.png) | ![建筑推进](docs/gallery.png) | ![第一人称森林公路](docs/forest.png) |
| 环绕、推进、升高 | 推进、第一人称、升高 | 第一人称、推进、升高 |

### 高级批量操作

1. 准备 [Blender 4.3.2](https://download.blender.org/release/Blender4.3/) 和带 Tkinter 的 Python 3.10+。点击「高级工作台」，或在项目目录运行 `python studio.py`。如果 Blender 路径为空，点击“浏览”选择 `blender.exe`。
2. 点击场景卡片，选好镜头、配色、分辨率和时长，点击“当前设置入队”。也可以直接试用下面三行描述，点击“识别描述并加入队列”。
3. 核对队列。双击一行可载入参数，修改后重新入队并移除旧行。先勾选“仅首帧 PNG”试构图能节约时间，入队后再改设置不会改变已排队的任务。
4. 点击“开始渲染”。每批生成一个独立目录，每项都有单独的输出子目录和日志。已完成任务标为绿色，失败项为红色。停止会终止当前渲染，保留已完成的文件，可能留下未完成的临时文件。

```text
环绕一辆青色跑车，横屏 6 秒
夕阳下沿着建筑长廊推进，1280x720，5 秒
第一人称穿越森林公路，竖屏 8 秒，24 帧
```

**文字控制的范围**：自带小型中英文 TF-IDF 近邻分类器，按示例语句识别四种场景，用规则提取镜头、色调、数字时长、分辨率和帧率。无需 API 密钥，文字留在本机。没有提及的参数沿用面板值，描述入队默认使用自动镜头，种子逐行递增。颜色映射到三套预设。识别可能出错，请查看队列。它只能组合已有模板，不能按任意提示生成新模型。第一人称沿预设路径前行，不含人物、车内或交互操控。

## 命令行与镜头预设

无需额外的系统 Python 即可用 Blender 直接渲染。请保留同目录下的 `director.py` 与 `locations.py`。

```sh
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --prompt "第一人称穿过黄昏的森林公路，6秒" --seed 7 --blend --out ride
blender -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --scene car --motion crane --theme ink --out car-shot
```

| 场景 `--scene` | 支持镜头 `--motion`，第一项为自动选择 | 种子 `--seed` 的作用 |
| --- | --- | --- |
| car | orbit、dolly、crane | 改变起始角度 |
| gallery | dolly、pov、crane | 改变铺装、植被与远山 |
| forest | pov、dolly、crane | 改变路形、树林和远山 |
| studio（默认） | orbit | 转台不使用种子 |

手动命令行参数优先于描述。镜头与场景不匹配时会报错。仅转台支持外部模型、透明背景和统一材质。俯角设置只影响转台。仅转台与汽车环绕是完整循环。运行测试时可设置 `BLENDER_EXE` 为 Blender 完整路径，并设置 `ORBIT_GUI_TEST=1` 启用真实桌面队列测试。

## 单独使用模型转台

![Blender 自动生成的 360 度产品展示动画](preview.gif)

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

- **命令行批量任务被中断了？** 在原命令末尾加上 `--skip-existing`，跳过已有完整输出的模型。未完成的视频会从第一帧开始。该选项只检查文件存在且非空，修改参数后请换用新目录。
- **同名文件冲突？** 默认保留原文件。换一个 `--out` 目录最简单。只想重新生成部分模型时，可以单独指定文件。
- **想做透明背景视频？** 本工具的 MP4 不支持透明通道，`--transparent` 只能配合 `--still` 输出 PNG。
- **找不到 Blender？** 可在 PowerShell 设置 `$env:BLENDER_EXE = 'D:\Blender\blender.exe'`，路径换成自己的，再运行启动器。

## 范围与测试 / Scope and tests

面向静态网格。请使用可信模型，保留外部资源的相对位置。脚本隐藏模型自带的灯和相机、清除对象动画，并按网格包围盒取景。骨骼动作、形态键、实例和程序化变形可能导致取景偏差。未验证 Blender 5.x。

Designed for static meshes. Keep textures and sidecar files alongside trusted inputs. Imported cameras and lights are hidden, and object animation is cleared. Framing uses mesh bounds, so rigs, instances and deformation can produce unexpected results. Blender 5.x is untested.

Run `python -m unittest -v` with Python 3.10+ for argument tests. Set `BLENDER_EXE` to include the integration test. It generates four model formats locally, renders portrait stills and a short movie, checks overwrite protection, and reopens the saved scene to verify frame timing.

设置环境变量 `ORBIT_GUI_TEST=1`、`ORBIT_MODEL_TEST=1` 和 `BLENDER_EXE` 可开启桌面与模型导入测试。需要可用的图形桌面。使用 `ORBITFORGE_CACHE` 指定已准备好的 Poly Haven 缓存。测试使用临时项目。

## License

OrbitForge is licensed under [GPL-3.0-or-later](LICENSE). The ribbon example is generated entirely by the included script.
