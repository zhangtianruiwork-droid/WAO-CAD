<p align="center">
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/"><img src="docs/assets/hero.svg" width="100%" alt="WAO CAD — Local-first parametric 3D CAD for engineers and AI agents"></a>
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/tag/v7.0.1"><img src="https://img.shields.io/github/v/release/zhangtianruiwork-droid/WAO-CAD?color=175272&amp;label=Windows%20x64" alt="Latest release for Windows x64"></a>
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml"><img src="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml/badge.svg?branch=main" alt="Windows CI"></a>
  <a href="docs/agents.md"><img src="https://img.shields.io/badge/MCP-stdio-C84B14" alt="MCP over stdio"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-175272" alt="MIT license"></a>
</p>

<p align="center">
  <strong>Design a part, edit its features with an AI agent and verify the exported solid.</strong><br>
  让工程师与 AI 共同修改参数化零件，逐版核对导出的三维实体。
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Windows-x64.zip"><strong>Download for Windows</strong></a> ·
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/"><strong>Interactive 3D demo</strong></a> ·
  <a href="#connect-an-ai-agent">Connect AI</a> ·
  <a href="#简体中文"><strong>简体中文 ↓</strong></a>
</p>

**WAO CAD** is an open-source, local-first parametric 3D CAD workbench for Windows. Mechanical engineers and AI agents share the same feature tree and revision history. Model with the desktop tools, let an agent propose a change, or call the same operations from a script. The geometry runs on your workstation.

<table>
  <tr>
    <td width="33%" align="center">
      <a href="examples/gallery/split-clamp.stl"><img src="docs/assets/split-clamp.jpg" alt="Split clamp · Ø38 bore · STL" width="100%"></a><br>
      <a href="examples/split-clamp.json"><strong>Split clamp</strong></a><br><sub>Ø38 bore</sub>
    </td>
    <td width="33%" align="center">
      <a href="examples/gallery/pulley.stl"><img src="docs/assets/pulley.jpg" alt="V-belt pulley · 6 × Ø17 holes · STL" width="100%"></a><br>
      <a href="examples/pulley.json"><strong>V-belt pulley</strong></a><br><sub>6 × Ø17 holes</sub>
    </td>
    <td width="33%" align="center">
      <a href="examples/gallery/heat-sink.stl"><img src="docs/assets/heat-sink.jpg" alt="Heat sink · 2 × 12 fins · STL" width="100%"></a><br>
      <a href="examples/heat-sink.json"><strong>Heat sink</strong></a><br><sub>2 × 12 fins</sub>
    </td>
  </tr>
</table>

*Select a render to rotate its STL on GitHub. Select a part name to inspect the editable JSON. Dimensions are in mm.* [Rebuild all three parts](examples/verify_gallery.py)

## Try WAO CAD

| Start here | What you can do |
|---|---|
| **[Explore in your browser](https://zhangtianruiwork-droid.github.io/WAO-CAD/)** | Rotate a section and switch between a through hole and a blind hole. The demo displays two precomputed meshes. No account or upload. |
| **[Download the Windows x64 kit](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Windows-x64.zip)** | Build and edit parts locally. The **7.0.1 engineering preview** has a Simplified Chinese desktop UI. No AI subscription or SOLIDWORKS installation is required. |
| **[Open the example files](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Pulley-Example.zip)** | Compare two real STEP exports in your own CAD viewer. The ZIP includes the design and verification script. |
| **[Build from source](BUILD.md#developer-build)** | Compile the Rust host and modeling workers, run tests and assemble a portable application. |

**Install on Windows.** Extract the ZIP to an empty writable folder. Run `WAO-CAD-Setup-x64.exe` and type `y`. Setup verifies the pinned Python and OCP downloads and creates `WAO-CAD-7.0-x64.exe` beside it. Open that file, then choose **零件工作台 → 新建 → 导入 7 个示例零件和装配 → 创建示例项目** to load seven parts and an assembly.

The preview is unsigned. Check the [SHA-256 sums](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/SHA256SUMS.txt) before running it. Allow 1 GB for setup. WebView2 is recommended. For an isolated workstation, [stage the three runtime files](BUILD.md#windows-setup-kit) and use `--offline`. Once assembled, the workbench can run offline.

## One change you can measure

> On the pulley, change six web holes to eight. Keep the Ø17 mm holes on the Ø84 mm pitch circle. Leave the keyway and hub holes alone. Show the volume change before saving.

[![Two dimensioned pulley plans. The pitch circle, rim, hub holes and keyway stay fixed as the web pattern changes from six holes to eight.](docs/assets/pulley.svg)](examples/pulley.json)

Change `features[1].pattern.count` in the [four-feature design](examples/pulley.json). The cut passes through a **14 mm** web. Two more holes should remove **2 × π × 8.5² × 14 ≈ 6,355.442 mm³** to three decimals.

| Revision | Pattern | Solid volume | Reopened STEP |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | Valid |
| P0002 | 8 | 177,807.468934 mm³ | Valid |

<details>
<summary><strong>Reproduce the measurements in PowerShell</strong></summary>

Use a source checkout and Python 3.11+ for these optional scripts. Replace the executable path. The output folder must be new.

```powershell
$exe = 'C:\Apps\WAO-CAD-7.0-x64.exe'
python examples/pulley_roundtrip.py $exe --out .\pulley-output
python examples/verify_gallery.py $exe
```

The [pulley test](examples/pulley_roundtrip.py) creates an isolated project, previews both designs, saves two revisions, reopens both STEP exports and compares the volume difference with the two cylinders. The [gallery test](examples/verify_gallery.py) independently checks the three parts above and reports whether their STL bytes match the published meshes.

</details>

## Connect an AI agent

An MCP client can launch WAO CAD over local **stdio**. Replace the executable path in this example. Start with read-only access.

```json
{
  "mcpServers": {
    "wao": {
      "command": "C:\\Apps\\WAO-CAD-7.0-x64.exe",
      "args": ["--mcp-readonly"]
    }
  }
}
```

> Preview a hub with six holes. Report the feature names, volume and STEP validity. Leave the project unchanged.

| Task | Model Context Protocol tools | What to check |
|---|---|---|
| Understand the part | `cad_studio_describe` · `cad_studio_inspect` | Supported features, units, order and current revision |
| Propose a change | `cad_studio_recipe` · `cad_studio_preview` | Full feature list, solid validity, volume and STEP checks |
| Save after review | `cad_studio_commit` | Pass the current `base` on edits. If it changed, inspect and preview again. |
| Audit the result | `cad_studio_verify` · `cad_studio_exports` | Reopen the saved export and report the revision and files |

**36 tools** are available with `--mcp-readonly`. Switching to `--mcp` exposes **53 tools in total**. Write calls can execute without a desktop confirmation. Put approval in the client. [Follow the tested MCP session, including conflict handling →](docs/agents.md)

<details>
<summary><strong>CLI, loopback HTTP, model providers and data storage</strong></summary>

The CLI reads JSON from stdin. The following request returns a hub design.

```powershell
'{"kind":"hub"}' | & 'C:\Apps\WAO-CAD-7.0-x64.exe' --call studio_recipe | ConvertFrom-Json
```

- **HTTP** — `--serve --port 8799` starts a local, write-capable service on `127.0.0.1`. Keep it private. [API definitions](src/catalog.rs)
- **Built-in assistant** — Configure a Chat Completions-compatible endpoint, Anthropic Messages or Gemini generateContent. Supply your own endpoint and credentials. Review proposals before applying them. Client and provider behavior varies.
- **Storage** — Desktop, CLI and MCP share projects when they use the same `WAO_HOME`. The default is `%LOCALAPPDATA%\WAO CAD 7`. A cloud client can transmit geometry, paths, prompts and tool results. For private designs, check the client, logging policy and model endpoint as well as the CAD runtime.

</details>

## CAD capabilities and limits

| Workflow | What the preview supports | Scope |
|---|---|---|
| [Parametric parts](GUIDE.zh-CN.md) | Constrained sketches, extrusions, revolves, patterns, fillets, measurements and revisions | Imported STEP solids lack the original authoring history. |
| [Assemblies](ASSEMBLY.md) and [mechanisms](SPATIAL.md) | Instances, mates, sampled interference, BOMs and [closed linkages](LINKAGE.md) | A clear sample set cannot rule out collisions between samples. |
| [Drawings](DRAWING7.md) and [inspection](GDT.md) | Linked dimensions, selected tolerances, GD&T checks, SVG and DXF output | Only supported layouts and controls are covered. |
| [Surfaces](SURFACE.md) and [simulation](MULTI.md) | Surface continuity checks and coupled electrical, thermal and structural studies | Experimental. Review the mesh, loads and convergence independently. |
| [Manufacturing](MANUFACTURE.md) and [CAM](POST.md) | Sheet metal, cut lists and three-axis toolpath review | Offline review only. No production certification or machine commissioning. |

### What about SOLIDWORKS files?

The independent reader opens supported **SLDPRT, SLDASM and SLDDRW** documents directly. Work on copies and supply the referenced files. A supported save creates a new revision. Native editing is limited to recognized records and geometry.

[![A fixed 14 mm cut passes through 12 mm stock. In 16 mm stock the same cut leaves a 2 mm floor, adding one face.](docs/assets/wave-section.svg)](https://zhangtianruiwork-droid.github.io/WAO-CAD/)

**[Rotate this section in 3D →](https://zhangtianruiwork-droid.github.io/WAO-CAD/)** Increasing stock thickness from 12 to 16 mm changes the face count from seven to eight. The native writer needs a matching topology from the same design family or an earlier revision. Without it, the change is rejected.

<details>
<summary><strong>Native file matrix and test evidence</strong></summary>

- **[SLDPRT](NATIVE.md)** — Inspect recognized features, configurations, sketches and equations. Edit selected extrusion and cut dimensions. General face remapping and multi-configuration updates remain open.
- **[SLDASM](ASSEMBLY7.md)** — Expand nested instances, translate rigid groups and solve supported plane mates. Flexible subassemblies and arbitrary rotation are outside native writeback.
- **[SLDDRW](DRAWING7.md)** — Refresh selected front and top plate views and existing bilateral or symmetric tolerances. Other annotations and thumbnails may stay stale.

[Validation notes](ACCEPTANCE.md) separate the [7.0.1 results](docs/validation/wao-7.0.1.json), [7.0.0 measurements](docs/validation/wao-7.0.0.json) and earlier [isolated Windows run](docs/validation/final-evidence.json). Matching volume alone cannot prove design intent or lossless interoperability. WAO CAD is independent of Dassault Systèmes.

</details>

## Under the hood

| Layer | Implementation |
|---|---|
| Workbench | [Three.js viewport](web) and WebView2 desktop host |
| Automation | [Rust](src) handles project revisions, CLI, loopback HTTP and MCP. [Rattle](https://github.com/anthropics/rattle) Rust-dialect modules implement modeling and engineering rules. [The build](build.rs) compiles their Rust bodies with `rustc`. No formal verification is claimed. |
| Geometry | [Python and CadQuery OCP](engine) expose Open CASCADE solid modeling and STEP exchange. A separate [Rust worker](independent/src) handles supported native document records. |

## Build it with us

A useful contribution can start with one synthetic part and one expected measurement. Write in English or Chinese.

- **Mechanical designers** — [Report a reproducible CAD problem](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml) with units, constraints and the first incorrect revision.
- **Developers** — [Add a split-clamp edit and STEP regression · #1](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1).
- **Agent builders** — [Document a read-only session with your MCP client · #2](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2).

Keep customer files, credentials and proprietary manufacturing data out of public issues. [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Feature requests](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml)

**[MIT](LICENSE)** covers WAO CAD's original code. Dependencies keep their own licenses. Thanks to Open CASCADE, CadQuery OCP, cadmpeg, Rust, Rattle, Python, Three.js, Lucide, WebView2 bindings, MCP and Blender, and to Sculta Rattle for the early inspiration. See the [project credits](THIRD_PARTY.md) and [dependency inventory](licenses/DEPENDENCIES.md).

---

## 简体中文

<p align="center">
  <a href="#readme"><strong>English</strong></a> ·
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Windows-x64.zip"><strong>下载 Windows 版</strong></a> ·
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh"><strong>在线三维演示</strong></a> ·
  <a href="README.zh-CN.md">独立中文版</a> ·
  <a href="CONTRIBUTING.md">参与贡献</a>
</p>

**WAO CAD** 是一款面向机械工程师和 AI 智能体的开源参数化三维 CAD。你可以在 Windows 桌面上设计零件，让 AI 读取同一棵特征树、提出尺寸修改，也可以用脚本批量建模。几何计算在本机完成，每次保存都会留下可追溯的版本。

<table>
  <tr>
    <td width="33%" align="center">
      <a href="examples/gallery/split-clamp.stl"><img src="docs/assets/split-clamp.jpg" alt="开口夹座 · Ø38 夹持孔 · STL" width="100%"></a><br>
      <a href="examples/split-clamp.json"><strong>开口夹座</strong></a><br><sub>Ø38 夹持孔</sub>
    </td>
    <td width="33%" align="center">
      <a href="examples/gallery/pulley.stl"><img src="docs/assets/pulley.jpg" alt="单槽带轮 · 6 × Ø17 通孔 · STL" width="100%"></a><br>
      <a href="examples/pulley.json"><strong>单槽带轮</strong></a><br><sub>6 × Ø17 通孔</sub>
    </td>
    <td width="33%" align="center">
      <a href="examples/gallery/heat-sink.stl"><img src="docs/assets/heat-sink.jpg" alt="双列散热器 · 2 × 12 片鳍片 · STL" width="100%"></a><br>
      <a href="examples/heat-sink.json"><strong>双列散热器</strong></a><br><sub>2 × 12 片鳍片</sub>
    </td>
  </tr>
</table>

*点图片可在 GitHub 旋转查看 STL，点零件名可查看可编辑的 JSON 特征定义。图中尺寸单位为 mm。* [复现三件样品](examples/verify_gallery.py)

## 从这里开始

| 入口 | 可以做什么 |
|---|---|
| **[在线剖切演示](https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh)** | 旋转样件，切换通孔与盲孔。浏览器展示两版实测网格，无需注册或上传文件。 |
| **[下载 Windows x64 安装包](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Windows-x64.zip)** | **7.0.1 工程预览版**，简体中文桌面界面。无需订阅 AI 服务或安装 SOLIDWORKS。 |
| **[下载带轮示例](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/WAO-CAD-7.0.1-Pulley-Example.zip)** | 在自己的 CAD 软件中对比两份 STEP。压缩包附带设计参数与核验脚本。 |
| **[从源码构建](BUILD.md#developer-build)** | 编译 Rust 主程序与建模模块，运行测试，组装便携程序。 |

**安装和首次建模**　把 ZIP 解压到有写入权限的空文件夹。运行 `WAO-CAD-Setup-x64.exe` 并输入 `y`，安装器会下载 Python 和 OCP，核对校验值并在同目录生成 `WAO-CAD-7.0-x64.exe`。打开它，依次选择 **零件工作台 → 新建 → 导入 7 个示例零件和装配 → 创建示例项目**。

预览版尚未进行代码签名，请核对 [SHA-256 校验清单](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.1/SHA256SUMS.txt)。安装时预留 1 GB 空间，桌面端推荐使用 WebView2。内网电脑可[预先备好三份运行库](BUILD.md#windows-setup-kit)，使用 `--offline` 安装。安装后可以断网建模。[中文操作手册](GUIDE.zh-CN.md)

## 用一道改孔任务验证结果

> 把带轮腹板的六个减重孔改成八个，保持孔径 17 mm、分布圆直径 84 mm、键槽和轮毂盲孔不变。先告诉我少了多少材料，确认后再保存。

[![带轮俯视图对比，腹板孔数从六个改为八个，分布圆、外缘、键槽和轮毂孔不变](docs/assets/pulley.svg)](examples/pulley.json)

[带轮设计](examples/pulley.json) 只有四个特征。修改第二个特征的 `features[1].pattern.count` 即可改变孔数。腹板厚 **14 mm**，两个新增通孔的理论去除体积为 **2 × π × 8.5² × 14 ≈ 6,355.442 mm³**。

| 版本 | 腹板孔数 | 实体体积 | STEP 回读 |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | 通过 |
| P0002 | 8 | 177,807.468934 mm³ | 通过 |

<details>
<summary><strong>在 PowerShell 中复现实测数据</strong></summary>

仅运行这两份示例脚本需要另备 Python 3.11 或更高版本。在源码根目录执行，替换程序路径，输出文件夹须为新目录。

```powershell
$exe = 'C:\Apps\WAO-CAD-7.0-x64.exe'
python examples/pulley_roundtrip.py $exe --out .\pulley-output
python examples/verify_gallery.py $exe
```

[带轮测试](examples/pulley_roundtrip.py) 在隔离目录中预览并保存两版设计，重新打开两份 STEP，核对体积差和版本历史。[样件测试](examples/verify_gallery.py) 会重新构建上方三件零件，检查 STEP 面数和体积，并报告 STL 与仓库网格是否逐字节相同。

</details>

## 接入 AI 智能体

在能通过本地 **stdio** 启动进程的 MCP 客户端中添加以下配置，用实际路径替换示例。建议先用只读模式。

```json
{
  "mcpServers": {
    "wao": {
      "command": "C:\\Apps\\WAO-CAD-7.0-x64.exe",
      "args": ["--mcp-readonly"]
    }
  }
}
```

> 预览一个带六个孔的轮毂，列出特征名称、实体体积和 STEP 核验结果，先不保存。

| 任务 | MCP 工具 | 核对内容 |
|---|---|---|
| 了解设计 | `cad_studio_describe` · `cad_studio_inspect` | 支持的特征、单位、构建顺序和当前版本 |
| 提出修改 | `cad_studio_recipe` · `cad_studio_preview` | 完整特征列表、实体有效性、体积和 STEP 检查结果 |
| 审阅后保存 | `cad_studio_commit` | 修改已有项目时传入当前 `base`。版本冲突时重新读取并预览。 |
| 核验结果 | `cad_studio_verify` · `cad_studio_exports` | 回读已保存的文件，报告版本和导出路径 |

`--mcp-readonly` 提供 **36 个工具**。改用 `--mcp` 后总计 **53 个工具**。写入调用可直接执行，如需人工审批，请在客户端设置确认步骤。[查看实测接入流程与冲突处理 →](docs/agents.zh-CN.md)

<details>
<summary><strong>命令行、本地 HTTP、模型接口和数据存储</strong></summary>

命令行从标准输入接收 JSON。以下命令返回一份轮毂设计。

```powershell
'{"kind":"hub"}' | & 'C:\Apps\WAO-CAD-7.0-x64.exe' --call studio_recipe | ConvertFrom-Json
```

- **本地 HTTP**　`--serve --port 8799` 在 `127.0.0.1` 上启动可写服务。请保持本机访问，避免对外开放。[接口定义](src/catalog.rs)
- **内置助手**　支持 Chat Completions 兼容接口、Anthropic Messages 和 Gemini generateContent。需要自行配置服务地址和凭据，应用建议前请核对参数。不同模型和客户端的实际表现可能不同。
- **项目目录**　桌面端、CLI 和 MCP 使用相同的 `WAO_HOME` 即可共享项目，默认目录是 `%LOCALAPPDATA%\WAO CAD 7`。云端客户端可能发送几何信息、文件路径、提示词和工具返回值。保密设计还应核对客户端、模型服务与日志策略。

</details>

## 功能和适用范围

| 工作 | 当前能力 | 使用边界 |
|---|---|---|
| [参数化零件](GUIDE.zh-CN.md) | 约束草图、拉伸、旋转、阵列、圆角、测量与历史版本 | 导入 STEP 实体无法恢复源软件的特征历史。 |
| [装配](ASSEMBLY.md)和[机构](SPATIAL.md) | 实例、配合、离散采样干涉检查、BOM 和[闭环机构](LINKAGE.md) | 采样点之间仍可能发生碰撞。 |
| [工程图](DRAWING7.md)和[检验](GDT.md) | 关联尺寸、部分公差、形位公差检查、SVG 和 DXF 导出 | 仅适用于已支持的布局和公差类型。 |
| [曲面](SURFACE.md)和[仿真](MULTI.md) | 曲面连续性检查、电热结构耦合分析 | 仍处于实验阶段，需独立复核网格、载荷和收敛性。 |
| [制造](MANUFACTURE.md)和 [CAM](POST.md) | 钣金、下料清单和三轴刀路审阅 | 仅供离线审阅，未经生产认证或实机调试。 |

### 可以直接打开 SOLIDWORKS 文件吗？

可以。独立引擎能直接打开支持范围内的 **SLDPRT、SLDASM 和 SLDDRW**。请使用副本，并一并提供引用文件。受支持的修改会保存为新版本，写回范围取决于能识别的记录和几何结构。

[![同一处 14 mm 深的切除在 12 mm 厚的材料上形成通孔，厚度改为 16 mm 后形成留底 2 mm 的盲孔](docs/assets/wave-section.svg)](https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh)

**[旋转查看剖面 →](https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh)** 材料从 12 mm 加厚到 16 mm，孔底多出一个面，总面数从 7 变为 8。原生写回需要同源变体或历史版本提供目标拓扑。缺少相应结构时，程序会拒绝这次修改。

<details>
<summary><strong>查看原生格式支持矩阵与测试依据</strong></summary>

- **[SLDPRT 零件](NATIVE.md)**　读取已识别的特征、配置、草图与方程，修改部分拉伸和切除尺寸。任意面引用迁移和多配置同步仍待完善。
- **[SLDASM 装配](ASSEMBLY7.md)**　展开嵌套实例，平移刚性组，求解支持的基准面配合。柔性子装配和任意旋转尚不能写回。
- **[SLDDRW 工程图](DRAWING7.md)**　刷新指定板件的正视图、俯视图和已有双向或对称公差。其他标注和缩略图可能仍保留旧值。

[验收说明](ACCEPTANCE.md) 分别列出 [7.0.1 结果](docs/validation/wao-7.0.1.json)、[7.0.0 记录](docs/validation/wao-7.0.0.json)与早期[隔离 Windows 测试](docs/validation/final-evidence.json)。体积一致无法单独证明设计意图完整保留，也无法保证任意文件无损往返。WAO CAD 与 Dassault Systèmes 无关联。

</details>

## 技术架构

| 层次 | 实现 |
|---|---|
| 工作台 | [Three.js 三维视口](web)与 WebView2 桌面宿主 |
| 应用和自动化 | [Rust 主程序](src)管理版本、命令行、本地 HTTP 和 MCP。[Rattle](https://github.com/anthropics/rattle) 的 Rust 方言模块实现部分建模和工程规则。[构建脚本](build.rs)用 `rustc` 编译这些模块的 Rust 代码，目前未做形式化证明。 |
| 几何和文件 | [Python 和 CadQuery OCP](engine) 调用 Open CASCADE 处理实体与 STEP。[独立 Rust 进程](independent/src)处理受支持的原生文档记录。 |

## 一起完善 WAO CAD

一个能公开的合成零件和一条预期测量值，就能帮助我们定位问题。欢迎使用中文或英文提交 Issue 和 Pull Request。

- **机械设计师**可以[报告可复现的建模问题](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml)，请附上单位、约束和首次出错的版本。
- **开发者**可以[为开口夹座补充一次修改和 STEP 回读测试 · #1](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1)。
- **AI 工作流作者**可以[分享一份只读 MCP 客户端配置和试用记录 · #2](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2)。

请勿公开客户图纸、凭据和制造机密。[贡献指南](CONTRIBUTING.md) · [安全政策](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md) · [提出新功能](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml)

WAO CAD 原创代码采用 **[MIT 许可证](LICENSE)**，第三方组件保留各自许可。感谢 Open CASCADE、CadQuery OCP、cadmpeg、Rust、Rattle、Python、Three.js、Lucide、WebView2 绑定、MCP 和 Blender，也感谢 Sculta Rattle 带来的早期启发。详见[开源项目致谢](THIRD_PARTY.md)与[完整依赖清单](licenses/DEPENDENCIES.md)。
