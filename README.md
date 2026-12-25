<div align="center">

![Minecraft Architect AI Skill — Codex](assets/banner.png)

**用自然语言规划建筑，在浏览器中检查每个方块。**  
Plan a Minecraft Java build in plain language, then inspect it block by block in your browser.

![Codex Skill · Python 3.10+ · WebGL · NBT · Sponge v3 · Litematica](assets/support.svg)

[**中文**](#中文)　·　[**English**](#english)　·　[环境准备 / Setup](#setup)　·　[命令行 / CLI](#cli)　·　[SKILL.md](minecraft-scene-design/SKILL.md)

</div>

---

## 中文

**Minecraft Architect AI Skill** 将建筑设计、方块建模与结构检查串在一起。让 Codex 根据占地、风格和用途生成工程，或用 Python 直接处理 JSON。交付物包括可离线打开的 3D 网页、材料清单和可回读的结构文件。

> **只在浏览器中预览**  
> 工具以只读方式从本地原版 JAR 加载模型和贴图，不启动游戏、启动器或服务器，也不向存档写入建筑。

### 从设计到交付

| 阶段 | 主要功能 | 可以检查什么 |
| --- | --- | --- |
| 建筑设计 | 按地区、时期与用途选择建筑传统，推敲开间、柱网、屋面和纹样 | 远看轮廓，近看构件比例与纹样收口 |
| 建模与场地 | 用 JSON 或 Python 组织拱券、穹顶、阵列和地形，只读测量 Java 区块 | 占地边界、保护范围、地面高差 |
| 结构与通行 | 检测分离构件，按声明检查接点、屋面覆盖、路网与视线 | 柱梁断点、屋面漏格、桥头缺口、楼梯方向、入口净空 |
| 网页审阅 | 加载原版贴图，旋转、剖切、点选方块，沿指定路线漫游 | 材质朝向、室内布局、昼暮效果及天空光与方块光分布 |
| 导出与复核 | 输出结构、材料清单与检查报告，支持分区、续建和逐格回读 | 文件尺寸、版本、坐标、方块状态和分区完整性 |

### 安装

1. 点击仓库上方的 **Code → Download ZIP** 并解压，找到包含 `SKILL.md`、`references/` 和 `scripts/` 的 **`minecraft-scene-design`** 文件夹。保留这个文件夹及其内部结构。
2. **使用 Codex** 时，将整个文件夹复制到下表的一个位置。若技能列表没有刷新，重启 Codex。**只用命令行** 时可跳过复制，直接在解压目录工作。
3. 使用 Python 3.10 或更高版本，按下方[环境准备](#setup)安装依赖并运行自检。请让 Codex 使用同一 Python 环境。

| 使用范围 | 安装后应存在的文件 |
| --- | --- |
| Windows 当前用户 | `%USERPROFILE%\.agents\skills\minecraft-scene-design\SKILL.md` |
| macOS / Linux 当前用户 | `~/.agents/skills/minecraft-scene-design/SKILL.md` |
| 仅当前项目 | `<项目根目录>/.agents/skills/minecraft-scene-design/SKILL.md` |

### 在 Codex 中使用

在项目中输入 `$minecraft-scene-design` 调用技能。把下面方括号里的内容换成自己的要求。首轮先明确尺寸、入口和用途，便于后续调整。

<details>
<summary><strong>展开可复制的建筑任务模板</strong></summary>

```text
使用 $minecraft-scene-design 设计并建造 [建筑用途]。
占地 [宽 × 深]，限高 [高度]，主入口朝 [方向]，建筑风格为 [地区与时期]。
目标 Java 版为 [版本]，本地原版 JAR 位于 [完整路径]。
在独立工程目录保存 job.json。检查柱梁、屋面、道路和入口，标明未检查项。
将原版材质网页 3D 预览保存为 preview.html，附材料清单和检查报告。
导出 [目标格式] 并回读核对，不启动游戏。
```

</details>

打开生成的 `preview.html`。拖动旋转，滚轮缩放，按住 Shift 拖动平移，点击方块查看坐标和状态。调整 **剖切 Y** 查看室内。工程声明了 `roads[].lines` 时，可以选路线并点击 **沿路漫游**。

> **检查范围**　整体连通不保证每根柱子都接到梁上。用 `joints` 声明接点，用 `covers` 指定应封闭的屋面，用 `roads[].lines` 标出即使能绕行也不能中断的路段。光照、透明排序和行走均为离线模拟。动画纹理使用首帧。

[继续阅读环境准备与命令行流程 ↓](#setup)

---

## English

**Minecraft Architect AI Skill** turns a design brief into a block model, a walkable WebGL preview, a material list and verified structure files. Let Codex plan the build from its footprint and style, or run the Python tools on a JSON project.

> **Browser-only 3D previews**  
> The tools read models and textures from a local vanilla JAR. Minecraft, its launcher and servers stay closed. The tools leave world saves untouched.

### Features

| Stage | Tools | What to review |
| --- | --- | --- |
| Design | Choose a regional tradition, period and building type. Lay out bays, columns, roofs and ornament. | Silhouette, proportions and how patterns meet at corners |
| Modeling and terrain | Compose arches, domes, arrays and terrain in JSON or Python. Survey Java chunks in read-only mode. | Footprint, protected areas and changes in elevation |
| Structure and access | Detect detached parts. Check declared joints, roof coverage, routes and sightlines. | Beam gaps, roof holes, bridge approaches, stair orientation and headroom |
| Browser review | Inspect vanilla textures, slice floors, pick blocks and follow named routes. | Texture alignment, interiors, daylight, dusk, skylight and block light |
| Export and verification | Export structures, material counts and reports. Split large jobs into tiles and resume interrupted exports. | Dimensions, versions, coordinates, block states and tile completeness |

### Installation

1. Select **Code → Download ZIP** on the repository page and extract the archive. Locate the **`minecraft-scene-design`** folder containing `SKILL.md`, `references/` and `scripts/`. Keep those files together.
2. **For Codex**, copy the entire folder to one location below. Restart Codex if the skill does not appear. **For CLI use only**, skip this step and work from the extracted folder.
3. Use Python 3.10 or newer. Follow [Setup](#setup) to install dependencies and run the tests. Have Codex use the same Python environment.

| Scope | Expected file after installation |
| --- | --- |
| Windows user | `%USERPROFILE%\.agents\skills\minecraft-scene-design\SKILL.md` |
| macOS / Linux user | `~/.agents/skills/minecraft-scene-design/SKILL.md` |
| Current project only | `<project-root>/.agents/skills/minecraft-scene-design/SKILL.md` |

### Using Codex

Invoke `$minecraft-scene-design` in your project. Replace the bracketed fields in this brief.

<details>
<summary><strong>Expand the copyable design brief</strong></summary>

```text
Use $minecraft-scene-design to design and build [building type].
Footprint [width × depth], height limit [height], main entrance facing [direction].
Use [region and period] as the architectural style.
Target Java Edition [version]. My local vanilla JAR is at [full path].
Save job.json in a separate project directory. Check beam connections,
roof coverage, paths and entrances. List anything left untested.
Save the vanilla-textured 3D preview as preview.html. Include material counts and a report.
Export [format] and verify it by reading it back. Do not launch the game.
```

</details>

Open `preview.html` in a WebGL browser. Drag to rotate, scroll to zoom, Shift-drag to pan and click a block to inspect its coordinates and state. Use **剖切 Y** to reveal interiors. With `roads[].lines` defined, select a route and click **沿路漫游** to follow it.

> **Coverage**　A connected building can still have a gap above a column. Declare critical connections in `joints`, closed roof areas in `covers` and mandatory paths in `roads[].lines`. Lighting, transparency and movement are approximations. Animated textures use their first frame.

---

## Setup

**环境准备 · Python environment**

在含有 `SKILL.md` 的目录打开终端。建议使用独立的 Python 环境。下文的 `python` 指该环境的解释器。  
Open a terminal in the folder containing `SKILL.md`. A virtual environment is recommended. Use its Python interpreter for every command below.

```sh
python --version
python -m pip install "nbtlib>=2,<3" numpy Pillow
python -B scripts/selftest.py
```

| 依赖 / Requirement | 用途 / Purpose |
| --- | --- |
| Python 3.10+ | 基础建模、几何检查与导出 · Modeling, geometry checks and export |
| nbtlib 2.x | 区块读取、文件回读、分区 · Chunk reading, file verification and tiling |
| NumPy + Pillow | 离线光照与原版纹理处理 · Light simulation and texture processing |
| Java Edition JAR + WebGL | 生成并查看原版材质网页 · Generate and view the textured web preview |

自检中的 `SKIP` 表示该功能尚未测试。自检使用合成数据，实际工程仍需核对资源版本。  
A `SKIP` means that check did not run. The tests use synthetic data. Check the actual JAR separately.

## CLI

**命令行工作流 · Command-line workflow**

### 1. 确认版本 / Identify the version

将 `/path/to/client.jar` 替换为本机未修改的原版 JAR 完整路径。常规安装可在游戏目录的 `versions/<版本>/<版本>.jar` 查找。工具以只读方式打开归档。  
Replace `/path/to/client.jar` with the full path to an unmodified local vanilla JAR. A standard installation usually stores it under `versions/<version>/<version>.jar` in the game directory. The file is read as an archive.

```sh
python -B scripts/scene.py resources --client "/path/to/client.jar"
```

### 2. 准备工程 / Prepare the job

使用 Codex 生成的 `job.json`，或按[操作与参数](minecraft-scene-design/references/tools.md)编写。以下命令中的 `job.json` 和输出文件名都可以换成带引号的工程路径。  
Use the `job.json` generated by Codex or write one following the [operation reference](minecraft-scene-design/references/tools.md). Replace the input and output names below with quoted project paths as needed.

| 字段 / Field | 规则 / Rule |
| --- | --- |
| `data_version` | 填入上一步返回的整数 · Use the integer returned by the previous command |
| `ops` | 必填的有序操作数组，后写覆盖先写 · Required ordered operations, later writes take precedence |
| `limit`, `protected` | 施工边界和禁改区域 · Build bounds and protected volumes |
| `joints`, `covers`, `roads`, `rays` | 按设计声明检查范围 · Declare the connections, roof areas, paths and sightlines to test |

坐标按 X、Y、Z 排列，Y 向上。`box` 包含下界，不包含上界。  
Coordinates are ordered X, Y, Z with Y up. A `box` includes its lower corner and excludes its upper bounds.

### 3. 检查与预览 / Check and preview

```sh
python -B scripts/scene.py check job.json --client "/path/to/client.jar"
python -B scripts/scene.py build job.json --client "/path/to/client.jar" --html preview.html --report report.json --csv materials.csv --light light.json
```

检查通过后再运行第二条命令。打开网页，核对 `report.json` 的 `web.version`、`web.defaults` 和 `web.unresolved`。未解析数量应为零。  
Run the second command after the first succeeds. Open the page and review `web.version`, `web.defaults` and `web.unresolved` in `report.json`. The unresolved count should be zero.

### 4. 导出与回读 / Export and verify

```sh
python -B scripts/scene.py build job.json --nbt build.nbt
python -B scripts/scene.py check job.json build.nbt
```

| 格式 / Format | 输出选项 / Flag | 适用场景 / Use |
| --- | --- | --- |
| Java Structure | `--nbt build.nbt` | 保留显式空气，省略未写格 · Keeps explicit air and skips unspecified cells |
| Sponge v3 | `--schem build.schem` | 整个包围盒 · Full bounding box |
| Litematica v6 | `--litematic build.litematic` | 单区域投影 · Single-region schematic |

> **空气覆盖 · Air replacement**  
> 对于后两种格式，存在未写格时，只有确认允许将它们填为空气，才在任务中设置 `"fill_air": true`。导入前核对替换范围。  
> The last two formats fill the entire bounding box. Set `"fill_air": true` only if unspecified cells may become air. Check the replacement area before importing.

面向原版结构方块时，若任一边超过 48 格，改用分区导出。首次运行使用尚不存在的目录。  
For vanilla structure blocks, split any build larger than 48 blocks on an axis. Start with a directory that does not yet exist.

```sh
python -B scripts/scene.py partition job.json tiles --edge 32
```

中断后使用相同任务和边长，追加 `--resume`。核对 `tiles/status.json` 中的 `complete` 为 `true`，按 `tiles/tiles.jsonl` 的 `origin` 定位分区。  
To continue an interrupted export, keep the job and edge length unchanged and append `--resume`. Verify that `complete` is `true` in `tiles/status.json`. Position tiles using `origin` in `tiles/tiles.jsonl`.

---

## 排错与阅读 / Troubleshooting and guides

| 现象 / Symptom | 处理 / Action |
| --- | --- |
| 找不到技能 / Skill missing | 检查是否多套了一层文件夹，核对安装路径 · Check for an extra directory above `SKILL.md` |
| `output unavailable` | 创建父目录并换用新文件名 · Create the parent directory and choose an unused file name |
| `road_gap` / `road_step` | 按坐标检查铺装、坡度、踏面朝向和净空 · Inspect paving, grade, stair direction and clearance at the reported coordinates |
| 网页生成失败 / Preview failed | 核对版本、依赖、方块属性和模型支持。工具不会用色块替代缺失贴图 · Check the version, packages, block properties and model support. Missing textures stop the build |

**发布提醒 · Publishing**　网页内嵌本次使用的纹理。公开分发工具时，请将本地 JAR 和生成的预览网页留在发布包外。  
The HTML embeds the textures used by the build. Keep local JARs and generated previews out of public tool releases.

[建筑设计 / Design](minecraft-scene-design/references/design.md) · [地域与风格 / Regional styles](minecraft-scene-design/references/regions.md) · [命令与数据 / CLI reference](minecraft-scene-design/references/tools.md)

*详细指南和网页控件使用中文。The detailed guides and viewer controls are in Chinese.*

[↑ 中文](#中文) · [↑ English](#english)
