<p align="center">
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/"><img src="docs/assets/hero.svg" width="100%" alt="WAO CAD — Parametric CAD for AI agents"></a>
</p>

<p align="center">
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/watch.html?lang=en"><img width="49%" src="docs/media/demo-en.gif" alt="▶ Watch in English · 30 seconds · Change a pulley from six holes to eight and verify the STEP export"></a>
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/watch.html?lang=zh"><img width="49%" src="docs/media/demo-zh.gif" alt="▶ 中文操作实录 · 30 秒 · 带轮六孔改八孔，导出并回读 STEP"></a>
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/tag/v7.0.2"><img src="https://img.shields.io/github/v/release/zhangtianruiwork-droid/WAO-CAD?color=175272&amp;label=Windows%20x64" alt="Latest release for Windows x64"></a>
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml"><img src="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml/badge.svg?branch=main" alt="Windows CI"></a>
  <a href="docs/agents.md"><img src="https://img.shields.io/badge/MCP-stdio-C84B14" alt="MCP over stdio"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-175272" alt="MIT license"></a>
</p>

<p align="center">
  <strong>Parametric 3D CAD for engineers and AI agents, running locally on Windows.</strong><br>
  在本机建立参数化零件，让工程师与 AI 共同修改特征、核验结果。
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip"><strong>Download for Windows</strong></a> ·
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html"><strong>3D assembly demo</strong></a> ·
  <a href="docs/contribute.md">First contribution</a> ·
  <a href="#contents">Contents</a> ·
  <a href="docs/tool-reference.md">53 tools</a> ·
  <a href="#简体中文"><strong>简体中文 ↓</strong></a>
</p>

## What is WAO CAD?

**WAO CAD** is an open-source, local-first parametric 3D CAD workbench for mechanical engineers and AI agents. Build a part in the Windows workbench, inspect its features from a script, and have an agent propose the next revision. All three routes use the same local modeling engine and project history.

A WAO design records **how to build a part**. The pulley below starts with a revolved profile, then adds a circular hole pattern, a keyway and three blind holes. You can change the pattern count and rebuild the solid without drawing a new profile. Reopen the exported STEP to check what another program will receive.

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

*Click a render to rotate its STL on GitHub. Click a name to read the editable features. Dimensions are in mm.* [Rebuild all three](examples/verify_gallery.py)

## Contents

| Use the workbench | Automate a design | Build and extend |
|---|---|---|
| [Download and install](#try-wao-cad) | [Write your first part](#your-first-part) | [Architecture](#under-the-hood) |
| [Edit a pulley](#one-change-you-can-measure) | [Feature syntax](#feature-reference) | [Build from source](#build-from-source) |
| [Explore an assembly](#inside-an-assembly) | [Connect an AI agent](#connect-an-ai-agent) | [Run tests](#running-tests) |
| [Formats and limits](#cad-capabilities-and-limits) | [CLI and HTTP](#cli-and-http) | [Troubleshooting](#troubleshooting) · [Contribute](#build-it-with-us) |

## Try WAO CAD

| Start here | What you can do |
|---|---|
| **[Explore in your browser](https://zhangtianruiwork-droid.github.io/WAO-CAD/)** | Rotate a section and switch between a through hole and a blind hole. The demo displays two precomputed meshes. No account or upload. |
| **[Download the Windows x64 kit](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip)** | Build and edit parts locally. The **7.0.2 engineering preview** includes English and Simplified Chinese in one Windows app. No AI subscription or SOLIDWORKS installation is required. |
| **[Open the example files](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Pulley-Example.zip)** | Compare two real STEP exports in your own CAD viewer. The ZIP includes the design and verification script. |
| **[Build from source](BUILD.md#developer-build)** | Compile the Rust host and modeling workers, run tests and assemble a portable application. |

**Install on Windows.** Extract the ZIP to an empty writable folder. Run `WAO-CAD-Setup-x64.exe` and type `y`. Setup verifies the pinned Python and OCP downloads and creates `WAO-CAD-7.0-x64.exe` beside it. Open that file, then choose **New → Import 7 samples and an assembly → Create samples** to load seven parts and an assembly.

**Language.** WAO CAD uses the preferred WebView2 or browser language on first launch. It starts in Simplified Chinese for Chinese locales and English otherwise. Save edits, then click **English** or **中文** in the header. The choice is stored locally across restarts. Project names and saved designs stay intact. Some diagnostics, archived drawings and reports retain their original language. [Suggest a translation](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=04-language.yml).

The preview is unsigned. Check the [SHA-256 sums](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/SHA256SUMS.txt) before running it. Allow 1 GB for setup. WebView2 is recommended. For an isolated workstation, [stage the three runtime files](BUILD.md#windows-setup-kit) and use `--offline`. Once assembled, the workbench can run offline.

### Pick a starting point

- **Try the built-in mechanism.** Open the seven-part sample library and load the mount, bushing and shaft in the assembly workbench. Select the shaft, move the playback control, then inspect the interference results. [See the same assembly in 3D](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html).
- **Start with your own design.** Create a sketch or primitive, add material, then cut holes or apply a fillet. Preview and measure before saving. Each save adds a revision. Restoring a previous state also creates a new revision.
- **Already have a model?** Use a copy. STEP provides the solid geometry. For supported native documents, open the original format with its references so the reader can inspect recognized design records. [Check the limits first](NATIVE.md).

## Your first part

Make an **80 × 50 × 8 mm plate** with four Ø6 through holes. The hole centers form a 60 × 30 mm rectangle. Now increase the thickness to **12 mm**. What must change besides the plate?

[![Dimensioned top view and two sections of the mounting plate. Increasing thickness from 8 mm to 12 mm preserves all four through holes.](docs/assets/mounting-plate.svg)](docs/first-part.md)

Run this in PowerShell from the folder containing the assembled EXE. It sends a feature tree to the local CLI. A preview does not commit a design revision.

```powershell
$exe = '.\WAO-CAD-7.0-x64.exe'
$plate = @{
    id = 'plate'
    features = @(
        @{op='add'; shape='box'; w=80; d=50; h=8}
        foreach ($y in -15, 15) {
            @{op='cut'; shape='cylinder'; x=-30; y=$y; z=-1; diameter=6; h=10
              pattern=@{type='linear'; count=2; dx=60; dy=0}}
        }
    )
}
$preview = $plate | ConvertTo-Json -Depth 6 -Compress | & $exe --call studio_preview | ConvertFrom-Json
$preview.report.step | Select-Object valid, faces, volume_mm3
```

Expect `valid = True`, **10 faces** and **31,095.221316 mm³**. The blank grows up from Z = 0. Each cutter begins 1 mm below it and ends 1 mm above it. To keep the holes open when thickness reaches 12 mm, increase cutter height from **10 to 14 mm**. Changing only the blank would leave a 3 mm floor.

| Saved design | Thickness | Cutter height | STEP volume |
|---|---:|---:|---:|
| P0001 | 8 mm | 10 mm | 31,095.221316 mm³ |
| P0002 | 12 mm | 14 mm | 46,642.831974 mm³ |

**[Save both revisions and inspect their history →](docs/first-part.md)** The [PowerShell 7 example](examples/mounting_plate.ps1) runs in a new workspace. It checks the volume against `(80 × 50 − 4 × π × 3²) × thickness` and writes two STEP files. Find it in the `examples` folder of the Windows kit.

### Feature reference

| Operation | Required geometry | Example in the repository |
|---|---|---|
| `add` or `cut` with `box` | Width `w`, depth `d`, height `h`. Center in XY, base at `z`. | [Heat sink base](examples/heat-sink.json) |
| `cylinder` | `diameter` and `h`, along local +Z | [Counterbores](examples/split-clamp.json) |
| `polygon` or `sketch` | Ordered vertices. Sketches can add dimensional and geometric constraints. | [Mount sketch](web/showcase.js) |
| `revolve` | A closed profile defined by radius and height pairs | [Pulley rim](examples/pulley.json) |
| `pattern` | Linear pitch `dx, dy` or polar center `cx, cy`. Count includes the original. | [Two fin rows](examples/heat-sink.json) |
| `fillet` | `radius` and an edge group such as `vertical`, `top` or `bottom` | [Rounded clamp base](examples/split-clamp.json) |

For regular studio parts, start with `add`. Each operation must change volume and leave a single valid solid. Version 7.0.2 accepts 1–32 features, up to 64 expanded operations and pattern counts of 2–32. Coordinates use mm and rotations use degrees. Query `studio_describe` for the full grammar, including sketch, fabrication and surface options.

## One change you can measure

> On the pulley, change six web holes to eight. Keep the Ø17 mm holes on the Ø84 mm pitch circle. Leave the keyway and hub holes alone. Show the volume change before saving.

[![Two dimensioned pulley plans. The pitch circle, rim, hub holes and keyway stay fixed as the web pattern changes from six holes to eight.](docs/assets/pulley.svg)](examples/pulley.json)

Change `features[1].pattern.count` in the [four-feature design](examples/pulley.json). The cut passes through a **14 mm** web. Two more holes should remove **2 × π × 8.5² × 14 ≈ 6,355.442 mm³** to three decimals.

| Revision | Pattern | Solid volume | Reopened STEP |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | Valid |
| P0002 | 8 | 177,807.468934 mm³ | Valid |

**[Switch the hole count and download either feature tree →](https://zhangtianruiwork-droid.github.io/WAO-CAD/#pulley)**

**[Check both STEP files in your CAD tool and share your result in #3](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3)** · One import report is enough. No WAO CAD installation needed.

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

## Inside an assembly

[![Exploded view of the mount, flanged bushing and cross-drilled shaft. Open the 3D assembly explorer.](docs/assets/ax3/exploded.svg)](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html)

**[Open the 3D assembly →](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html)**　[STEP](docs/assets/ax3/assembly.step) · [Bill of materials](docs/assets/ax3/bom.csv) · [Motion matrices](docs/assets/ax3/motion.csv) · [Source features](web/showcase.js)

Assemble the parts, hide the mount and advance the shaft one sample. The transverse hole rotates **45°**. The bushing stays fixed to its parent. Switch each component off to see why a change to the bore can affect the fit.

| Component | How it moves | Nominal dimensions |
|---|---|---|
| Mount | Fixed base | Ø36 mm seat |
| Flanged bushing | Rigidly attached to the mount | Ø35.94 mm body, Ø20 mm bore |
| Cross-drilled shaft | One rotational degree of freedom | Ø19.94 mm shaft, Ø4 mm cross hole |

The two diametral clearances are both **0.06 mm** before tolerances. WAO reopened the assembly STEP as **three solids** totaling **227,049.416284 mm³**. It checked all three component pairs at nine poses from 0° through 360°, including both endpoints. No sampled pose had interference. The gaps between samples still require review.

Assemblies refer to specific part revisions. After editing a part, use **Replace** (替换) to select its new revision and check the assembly again. The browser viewer uses the measured meshes and stored pose matrices. Exploding components changes the display only.

Run the [assembly example](examples/assembly_roundtrip.py) in the current source tree with Python 3.11+. Use a fresh output directory.

```powershell
python examples/assembly_roundtrip.py C:\Apps\WAO-CAD-7.0-x64.exe --out .\assembly-run
```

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

**[All 53 tools by task and permission →](docs/tool-reference.md)** · [Configuration and example messages](docs/agents.md) · [Report an integration issue](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=02-agents.yml)

## CLI and HTTP

Use the CLI for one operation at a time. Start a loopback service for software that needs a long-running process. Run these commands next to the executable. Both interfaces accept the same JSON parameters as the corresponding MCP tool.

| Interface | Example | Suitable for |
|---|---|---|
| Desktop | Review a part in the feature tree | Reviewing sketches, editing features and inspecting the viewport |
| CLI | `--call studio_recipe` | Batch jobs, regression tests and scripts |
| HTTP | `POST /api/studio_recipe` | Local applications and automation pipelines |
| MCP | `cad_studio_recipe` | Clients that can launch a local stdio server |

```powershell
'{"kind":"hub"}' | & .\WAO-CAD-7.0-x64.exe --call studio_recipe | ConvertFrom-Json
$server = Start-Process .\WAO-CAD-7.0-x64.exe -ArgumentList '--serve','--port','8799' -PassThru -WindowStyle Hidden
```

Once startup completes, use the same PowerShell window to confirm the version, count the OpenAPI paths and inspect the generated features. Port 8799 must be free before starting the service.

```powershell
$url = 'http://127.0.0.1:8799'
(Invoke-RestMethod "$url/ping").version
(Invoke-RestMethod "$url/openapi.json").paths.PSObject.Properties.Name.Count
$hub = Invoke-RestMethod "$url/api/studio_recipe" -Method Post -ContentType 'application/json' -Body '{"kind":"hub"}'
$hub.features | Format-Table name, op, shape
if (!$server.HasExited) { Stop-Process -InputObject $server }
```

The server supports writes. Keep it on the local machine. The last line stops the example process. Use `application/json` for tool requests. In 7.0.2 the request body limit for `/api/*` is 1 MiB. [HTTP implementation](src/http.rs) · [OpenAPI catalog](src/catalog.rs)

### Where the data goes

- **Local projects.** The default root is `%LOCALAPPDATA%\WAO CAD 7`. Set `WAO_HOME` before starting each process to point the desktop, CLI and agent at the same workspace. Use a different empty folder for experiments.
- **Model providers.** The built-in assistant accepts Chat Completions-compatible endpoints, Anthropic Messages and Gemini generateContent. Configure your endpoint and credentials. The release tests use protocol fixtures. Check your specific provider and client before use.
- **Confidential files.** A cloud client may send prompts, features, file paths or tool outputs to a service. For local-only work, use an approved local client and model, check logging and keep the HTTP port private. Read-only MCP prevents design commits through that process. Initialization and diagnostics can still write local files.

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

- **[SLDPRT](NATIVE.md)** — Inspect recognized features, configurations, sketches and equations. Edit selected extrusion and cut dimensions. General face remapping and multi-configuration updates remain open.
- **[SLDASM](ASSEMBLY7.md)** — Expand nested instances, translate rigid groups and solve supported plane mates. Flexible subassemblies and arbitrary rotation are outside native writeback.
- **[SLDDRW](DRAWING7.md)** — Refresh selected front and top plate views and existing bilateral or symmetric tolerances. Other annotations and thumbnails may stay stale.

[Validation notes](ACCEPTANCE.md) separate the [7.0.2 language and release checks](docs/validation/wao-7.0.2.json), [7.0.1 results](docs/validation/wao-7.0.1.json), [7.0.0 measurements](docs/validation/wao-7.0.0.json) and earlier [isolated Windows run](docs/validation/final-evidence.json). Matching volume alone cannot prove design intent or lossless interoperability. WAO CAD is independent of Dassault Systèmes.

## Under the hood

| Layer | Implementation |
|---|---|
| Workbench | [Three.js viewport](web) and WebView2 desktop host |
| Automation | [Rust](src) handles project revisions, CLI, loopback HTTP and MCP. [Rattle](https://github.com/anthropics/rattle) Rust-dialect modules implement modeling and engineering rules. [The build](build.rs) compiles their Rust bodies with `rustc`. No formal verification is claimed. |
| Geometry | [Python and CadQuery OCP](engine) expose Open CASCADE solid modeling and STEP exchange. A separate [Rust worker](independent/src) handles supported native document records. |

## Documentation

| I want to… | Read this | Check the implementation |
|---|---|---|
| Constrain a sketch and edit a feature | [First part](docs/first-part.md) · [Workbench guide](GUIDE.zh-CN.md) | [Part worker](engine/studio.py) |
| Inspect a BOM or study a linkage | [Assembly](ASSEMBLY.md) · [Planar](LINKAGE.md) · [Spatial](SPATIAL.md) | [Assembly tests](tools/test_showcase.py) |
| Check a surface or manufacturing feature | [Freeform surfaces](SURFACE.md) · [Manufacturing](MANUFACTURE.md) | [Surface test cases](tools/test_surface.py) |
| Review tolerances, physics or toolpaths | [GD&T](GDT.md) · [Coupled studies](MULTI.md) · [Postprocessors](POST.md) | [Engineering tests](tools/test_studies.py) |
| Read an existing design | [Native files](NATIVE.md) · [Nested assemblies](ASSEMBLY7.md) · [Linked drawings](DRAWING7.md) | [Independent reader](independent/src) |
| Integrate an assistant | [MCP walkthrough](docs/agents.md) · [53-tool reference](docs/tool-reference.md) | [Tool definitions](src/policy.rt) · [Protocol tests](tools/test_assist.py) |

All 11 desktop views support English and Simplified Chinese. Most specialist manuals remain in Chinese. The first-part tutorial, agent walkthrough and tool reference include English.

## Build from source

### Prerequisites

| Component | What to install on Windows x64 |
|---|---|
| Compiler and linker | Visual Studio 2022 Build Tools with MSVC C++ x64 and the Windows SDK. Start a Developer PowerShell configured for x64. |
| Rust | Stable MSVC toolchain and Cargo. The project was tested with Rust 1.95.0. |
| Geometry worker | CPython 3.11 x64 with pip. The build stages `cadquery-ocp-novtk` and `cadquery-ocp-proxy`, both pinned to `8.0.1.2.0`. |
| Optional checks | Node.js 22+ for UI tests. Python MCP SDK 1.x for `tools/test_release.py`. |
| Build resources | Several GB of free disk and preferably at least 16 GB RAM for an optimized native worker build. |

End users can skip the development tools by choosing the [setup kit](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip). The standard build omits the optional [SOLIDWORKS desktop adapter](DESKTOP.md).

### Get the source and compile

```powershell
git clone https://github.com/zhangtianruiwork-droid/WAO-CAD.git
Set-Location WAO-CAD
python -B -X utf8 tools/build.py
```

The build stages the runtime, compiles workers and runs checks. The output is `dist\WAO-CAD-7.0-x64.exe`. For an offline build, first populate the Cargo cache and [stage the pinned wheels](BUILD.md#windows-setup-kit), then run `python tools/build.py --offline --wheels D:\runtime-files`. See [BUILD.md](BUILD.md) for the installer target and runtime checksums.

## Running tests

From the repository root, run the checks for the component you changed. The two UI tests use a simulated DOM and require no npm install.

```powershell
cargo test --locked --release
cargo test --locked --release --manifest-path independent/Cargo.toml
cargo test --locked --release --manifest-path desktop/Cargo.toml
node tools/test_native_ui.mjs
node tools/test_quality_ui.mjs
```

After building the portable EXE, run a geometry or integration check. Each script creates an isolated project area.

```powershell
$exe = '.\dist\WAO-CAD-7.0-x64.exe'
python -B -X utf8 examples/verify_gallery.py $exe
python -B -X utf8 tools/test_showcase.py $exe
python -B -X utf8 tools/test_assist.py $exe
```

The [Windows CI workflow](.github/workflows/ci.yml) runs the Rust and UI checks. Packaged geometry tests, native fixtures and offline controller checks have separate requirements. The [validation report](ACCEPTANCE.md) distinguishes the published application from earlier isolated Windows and reference-application runs.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Setup stops because an EXE exists | Extract into a fresh writable directory. Setup protects an existing program. Keep your previous working copy. |
| Runtime downloads are blocked | Use [offline setup](BUILD.md#windows-setup-kit). Keep the three original filenames and verify each SHA-256. |
| The agent cannot see a project | Compare the Windows user and `WAO_HOME` in the two processes. Restart the connector after changing its environment. |
| A save reports `REVISION_CONFLICT` | Inspect the newest version, reapply the intended changes to the entire feature list, preview, then commit with the new `base`. |
| Holes became blind after thickening | Inspect the cutter start and height. For a native topology change, check the [variant requirements](NATIVE.md). |

[Back to contents ↑](#contents)

## Build it with us

**[Pick a first contribution](docs/contribute.md)** · Review a CAD term in the browser, verify an exported clamp or document an MCP session. Examples and acceptance checks are included. Write in English or Chinese.

- **Mechanical designers** — [Report a reproducible CAD problem](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml) with units, constraints and the first incorrect revision.
- **Developers** — [Add a split-clamp edit and STEP regression · #1](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1).
- **Agent builders** — [Document a read-only session with your MCP client · #2](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2).

Keep customer files, credentials and proprietary manufacturing data out of public issues. [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Feature requests](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml)

**[MIT](LICENSE)** covers WAO CAD's original code. Dependencies keep their own licenses. Thanks to Open CASCADE, CadQuery OCP, cadmpeg, Rust, Rattle, Python, Three.js, Lucide, WebView2 bindings, MCP and Blender, and to Sculta Rattle for the early inspiration. See the [project credits](THIRD_PARTY.md) and [dependency inventory](licenses/DEPENDENCIES.md).

---

## 简体中文

<p align="center">
  <a href="#readme"><strong>English</strong></a> ·
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip"><strong>下载 Windows 版</strong></a> ·
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html?lang=zh"><strong>三维装配演示</strong></a> ·
  <a href="docs/contribute.md#第一次参与-wao-cad">第一次参与</a> ·
  <a href="#中文目录">中文目录</a> ·
  <a href="README.zh-CN.md">独立中文版</a>
</p>

## WAO CAD 是什么

**WAO CAD** 是为机械工程师和 AI 智能体设计的开源参数化三维 CAD。你可以在 Windows 桌面上建立零件，交给脚本测量，再让 AI 提出尺寸修改。三种操作方式共用本机建模引擎和同一份项目历史。

一个 WAO 零件保留了**建模步骤**。以下方的带轮为例，先旋转截面生成轮体，再依次切出一圈减重孔、一道键槽和三个盲孔。想调整减重孔数量，只需改阵列参数就能重建。重新打开导出的 STEP，还可以检查别的软件拿到的实体。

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

*点图片可在 GitHub 旋转查看 STL，点零件名可查看可编辑的特征定义。尺寸单位为 mm。* [复现三个样件](examples/verify_gallery.py)

## 中文目录

| 使用工作台 | 自动化建模 | 构建与扩展 |
|---|---|---|
| [下载和安装](#从这里开始) | [制作首个零件](#制作首个零件) | [技术架构](#技术架构) |
| [修改带轮](#用一道改孔任务验证结果) | [特征参数速查](#特征参数速查) | [从源码构建](#从源码构建) |
| [拆解装配体](#拆解装配体) | [接入 AI](#接入-ai-智能体) | [运行测试](#运行测试) |
| [格式与适用范围](#功能和适用范围) | [命令行和本地接口](#命令行和本地接口) | [常见问题](#常见问题) · [参与贡献](#一起完善-wao-cad) |

## 从这里开始

| 入口 | 可以做什么 |
|---|---|
| **[在线剖切演示](https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh)** | 旋转样件，切换通孔与盲孔。浏览器展示两版实测网格，无需注册或上传文件。 |
| **[下载 Windows x64 安装包](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip)** | **7.0.2 工程预览版**，同一安装包支持简体中文和英文。无需订阅 AI 服务或安装 SOLIDWORKS。 |
| **[下载带轮示例](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Pulley-Example.zip)** | 在自己的 CAD 软件中对比两份 STEP。压缩包附带设计参数与核验脚本。 |
| **[从源码构建](BUILD.md#developer-build)** | 编译 Rust 主程序与建模模块，运行测试，组装便携程序。 |

**安装和首次建模**　把 ZIP 解压到有写入权限的空文件夹。运行 `WAO-CAD-Setup-x64.exe` 并输入 `y`，安装器会下载 Python 和 OCP，核对校验值并在同目录生成 `WAO-CAD-7.0-x64.exe`。打开它，依次选择 **零件工作台 → 新建 → 导入 7 个示例零件和装配 → 创建示例项目**。

**语言切换**　首次打开时跟随 WebView2 或浏览器的首选语言，中文环境使用简体中文，其他环境默认英文。保存修改后，点击顶部的 **English** 或 **中文** 即可切换，重启后仍然生效。项目名称和已保存的设计保持原样。部分底层诊断、归档图纸和报告保留原语言。[反馈术语或排版问题](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=04-language.yml)。

预览版尚未进行代码签名，请核对 [SHA-256 校验清单](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/SHA256SUMS.txt)。安装时预留 1 GB 空间，桌面端推荐使用 WebView2。内网电脑可[预先备好三份运行库](BUILD.md#windows-setup-kit)，使用 `--offline` 安装。安装后可以断网建模。[中文操作手册](GUIDE.zh-CN.md)

### 第一次打开工作台

- **体验内置机构**　导入示例库，在通用装配中打开安装座、衬套和转轴。选中转轴，拖动播放条并查看干涉检查结果。[在线查看这套装配](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html?lang=zh)
- **从头设计零件**　新建草图或基本体，增加材料，切孔或倒圆角。先预览和测量，再保存。恢复旧版本时会追加一个新版本，便于回溯。
- **打开已有模型**　先复制文件。STEP 适合交换实体。想查看支持的原生设计记录，请将原生文件与引用件一起打开。[先核对可编辑范围](NATIVE.md)

## 制作首个零件

做一块 **80 × 50 × 8 mm** 的安装板，四个 Ø6 通孔的中心围成 **60 × 30 mm** 的矩形。现在把板加厚到 **12 mm**。除了板厚，还得改哪个尺寸？

[![安装板俯视尺寸和两版等比例剖视图，厚度从 8 mm 加到 12 mm 后仍有四个通孔](docs/assets/mounting-plate.svg)](docs/first-part.md#安装板建模)

在生成的 EXE 所在文件夹打开 PowerShell，粘贴以下代码。它向本机命令行传入一棵特征树，预览时不会提交新版本。

```powershell
$exe = '.\WAO-CAD-7.0-x64.exe'
$plate = @{
    id = 'plate'
    features = @(
        @{op='add'; shape='box'; w=80; d=50; h=8}
        foreach ($y in -15, 15) {
            @{op='cut'; shape='cylinder'; x=-30; y=$y; z=-1; diameter=6; h=10
              pattern=@{type='linear'; count=2; dx=60; dy=0}}
        }
    )
}
$preview = $plate | ConvertTo-Json -Depth 6 -Compress | & $exe --call studio_preview | ConvertFrom-Json
$preview.report.step | Select-Object valid, faces, volume_mm3
```

预期返回 `valid = True`、**10 个面**和约 **31,095.221316 mm³**。板底位于 Z = 0。切孔从板底下方 1 mm 开始，在板顶上方 1 mm 结束。加厚后要把切除高度从 **10 mm 改成 14 mm**。如果只改板厚，原来的切除会留下 3 mm 厚的孔底。

| 保存版本 | 板厚 | 切除高度 | STEP 回读体积 |
|---|---:|---:|---:|
| P0001 | 8 mm | 10 mm | 31,095.221316 mm³ |
| P0002 | 12 mm | 14 mm | 46,642.831974 mm³ |

**[保存两版并核对修改历史 →](docs/first-part.md#安装板建模)**　[PowerShell 7 示例](examples/mounting_plate.ps1)会建立独立工作区，用 `(80 × 50 − 4 × π × 3²) × 板厚` 核对结果，并输出两份 STEP。脚本已包含在 Windows 安装包的 `examples` 目录。

### 特征参数速查

| 特征 | 关键参数 | 实际例子 |
|---|---|---|
| `box` 长方体 | 宽 `w`、深 `d`、高 `h`，XY 居中，底面位于 `z` | [散热器基板](examples/heat-sink.json) |
| `cylinder` 圆柱 | 直径 `diameter`、沿局部 +Z 方向的高度 `h` | [夹座沉孔](examples/split-clamp.json) |
| `polygon` 或 `sketch` | 按顺序给出顶点，草图还可以附加尺寸和几何约束 | [安装座草图](web/showcase.js) |
| `revolve` 旋转 | 用半径和高度组成的点列描述闭合截面 | [带轮轮缘](examples/pulley.json) |
| `pattern` 阵列 | 直线步距 `dx, dy` 或圆周中心 `cx, cy`，数量包括原始特征 | [双列鳍片](examples/heat-sink.json) |
| `fillet` 圆角 | 半径 `radius`，边组可选 `vertical`、`top`、`bottom` 等 | [夹座底板](examples/split-clamp.json) |

普通工作台零件从 `add` 开始。每一步都要改变体积，同时保持单个有效实体。7.0.2 支持 1–32 个特征，展开后最多 64 次操作，阵列数量为 2–32。坐标单位为毫米，角度单位为度。用 `studio_describe` 可查询完整规则，包括草图、制造特征和曲面选项。

## 用一道改孔任务验证结果

> 把带轮腹板的六个减重孔改成八个，保持孔径 17 mm、分布圆直径 84 mm、键槽和轮毂盲孔不变。先告诉我少了多少材料，确认后再保存。

[![带轮俯视图对比，腹板孔数从六个改为八个，分布圆、外缘、键槽和轮毂孔不变](docs/assets/pulley.svg)](examples/pulley.json)

[带轮设计](examples/pulley.json) 只有四个特征。修改第二个特征的 `features[1].pattern.count` 即可改变孔数。腹板厚 **14 mm**，两个新增通孔的理论去除体积为 **2 × π × 8.5² × 14 ≈ 6,355.442 mm³**。

| 版本 | 腹板孔数 | 实体体积 | STEP 回读 |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | 通过 |
| P0002 | 8 | 177,807.468934 mm³ | 通过 |

**[在线切换六孔和八孔并下载两版特征 JSON →](https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh#pulley)**

**[用自己的 CAD 复测两份 STEP，在 #3 分享结果](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3)** · 无需安装 WAO CAD，提交一次导入记录就能参与。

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

## 拆解装配体

[![安装座、翻边衬套、横孔转轴爆炸图，点击打开交互式三维装配](docs/assets/ax3/exploded.svg)](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html?lang=zh)

**[进入三维装配演示 →](https://zhangtianruiwork-droid.github.io/WAO-CAD/assembly.html?lang=zh)**　[装配 STEP](docs/assets/ax3/assembly.step) · [物料清单](docs/assets/ax3/bom.csv) · [运动矩阵](docs/assets/ax3/motion.csv) · [特征定义](web/showcase.js)

先合拢三件零件，隐藏安装座，再把转轴向前移动一格。横向销孔转过 **45°**，衬套和安装座之间的相对位置保持不变。逐件隐藏组件，就能看出哪里有配合间隙。

| 组件 | 配合关系 | 名义尺寸 |
|---|---|---|
| 安装座 | 固定基座 | 座孔 Ø36 mm |
| 翻边衬套 | 与安装座刚性连接 | 外径 Ø35.94 mm，内孔 Ø20 mm |
| 横孔转轴 | 一个转动自由度 | 轴径 Ø19.94 mm，销孔 Ø4 mm |

未计入公差时，两处直径间隙均为 **0.06 mm**。装配 STEP 回读得到 **3 个实体**，总体积 **227,049.416284 mm³**。程序从 0° 到 360° 取了含首尾在内的九个姿态，每个姿态检查三对组件，采样点均未发现干涉。采样点之间仍需另行检查。

装配引用的是指定零件版本。修改源零件后，需要使用“替换”选中新版本，再检查装配。网页读取导出网格和预先求解的位姿矩阵。调节分解距离只改变显示效果。

在当前源码根目录用 Python 3.11 或更高版本运行[装配示例](examples/assembly_roundtrip.py)，输出目录需为新目录。

```powershell
python examples/assembly_roundtrip.py C:\Apps\WAO-CAD-7.0-x64.exe --out .\assembly-run
```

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

**[按任务和权限查阅全部 53 个工具 →](docs/tool-reference.md)** · [配置与调用示例](docs/agents.zh-CN.md) · [反馈接入问题](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=02-agents.yml)

## 命令行和本地接口

单次操作可以用命令行。需要让其他软件持续调用时，可以启动本地 HTTP 服务。CLI、HTTP 和对应的 MCP 工具使用相同的 JSON 参数。

| 入口 | 操作示例 | 适合场景 |
|---|---|---|
| 桌面 | 打开零件工作台，检查特征树 | 审阅草图、调整参数和观察模型 |
| CLI | `--call studio_recipe` | 批处理、回归测试和脚本 |
| HTTP | `POST /api/studio_recipe` | 本地应用集成和自动化流程 |
| MCP | `cad_studio_recipe` | 能启动本地 stdio 服务的 AI 客户端 |

在 EXE 目录执行以下命令，先生成轮毂特征列表，再启动本地接口。

```powershell
'{"kind":"hub"}' | & .\WAO-CAD-7.0-x64.exe --call studio_recipe | ConvertFrom-Json
$server = Start-Process .\WAO-CAD-7.0-x64.exe -ArgumentList '--serve','--port','8799' -PassThru -WindowStyle Hidden
```

启动服务前请确认 8799 端口空闲。启动完成后，在同一个 PowerShell 窗口检查版本、统计 OpenAPI 路径并查看生成的特征。

```powershell
$url = 'http://127.0.0.1:8799'
(Invoke-RestMethod "$url/ping").version
(Invoke-RestMethod "$url/openapi.json").paths.PSObject.Properties.Name.Count
$hub = Invoke-RestMethod "$url/api/studio_recipe" -Method Post -ContentType 'application/json' -Body '{"kind":"hub"}'
$hub.features | Format-Table name, op, shape
if (!$server.HasExited) { Stop-Process -InputObject $server }
```

该服务可写，请只在本机使用。最后一行会停止示例进程。工具调用使用 `application/json`。7.0.2 的 `/api/*` 请求体上限为 1 MiB。[HTTP 实现](src/http.rs) · [OpenAPI 目录](src/catalog.rs)

### 设计数据保存在哪里

- **本地项目**　默认根目录为 `%LOCALAPPDATA%\WAO CAD 7`。在各个进程启动前设置同一 `WAO_HOME`，桌面、命令行和智能体即可访问同一个工作区。建议为试验另建空目录。
- **模型服务**　内置助手可配置 Chat Completions 兼容接口、Anthropic Messages 和 Gemini generateContent。需要自行提供服务地址与凭据。发行测试使用模拟响应，请在实际使用前验证所选模型和客户端。
- **保密设计**　云端客户端可能发送提示词、特征、文件路径和工具返回值。需要把数据留在本机时，请选用经过批准的本地客户端和模型，核对日志策略，避免开放 HTTP 端口。只读 MCP 禁止该进程提交设计，初始化和诊断仍可能写入本地文件。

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

- **[SLDPRT 零件](NATIVE.md)**　读取已识别的特征、配置、草图与方程，修改部分拉伸和切除尺寸。任意面引用迁移和多配置同步仍待完善。
- **[SLDASM 装配](ASSEMBLY7.md)**　展开嵌套实例，平移刚性组，求解支持的基准面配合。柔性子装配和任意旋转尚不能写回。
- **[SLDDRW 工程图](DRAWING7.md)**　刷新指定板件的正视图、俯视图和已有双向或对称公差。其他标注和缩略图可能仍保留旧值。

[验收说明](ACCEPTANCE.md) 分别列出 [7.0.2 双语及发布验证](docs/validation/wao-7.0.2.json)、[7.0.1 结果](docs/validation/wao-7.0.1.json)、[7.0.0 记录](docs/validation/wao-7.0.0.json)与早期[隔离 Windows 测试](docs/validation/final-evidence.json)。体积一致无法单独证明设计意图完整保留，也无法保证任意文件无损往返。WAO CAD 与 Dassault Systèmes 无关联。

## 技术架构

| 层次 | 实现 |
|---|---|
| 工作台 | [Three.js 三维视口](web)与 WebView2 桌面宿主 |
| 应用和自动化 | [Rust 主程序](src)管理版本、命令行、本地 HTTP 和 MCP。[Rattle](https://github.com/anthropics/rattle) 的 Rust 方言模块实现部分建模和工程规则。[构建脚本](build.rs)用 `rustc` 编译这些模块的 Rust 代码，目前未做形式化证明。 |
| 几何和文件 | [Python 和 CadQuery OCP](engine) 调用 Open CASCADE 处理实体与 STEP。[独立 Rust 进程](independent/src)处理受支持的原生文档记录。 |

## 专项文档

| 我想做什么 | 操作说明 | 实现与测试 |
|---|---|---|
| 约束草图、修改特征 | [第一个零件](docs/first-part.md#安装板建模) · [工作台手册](GUIDE.zh-CN.md) | [零件计算](engine/studio.py) |
| 检查物料清单、分析连杆 | [装配](ASSEMBLY.md) · [平面机构](LINKAGE.md) · [空间机构](SPATIAL.md) | [装配测试](tools/test_showcase.py) |
| 检查曲面或制造特征 | [自由曲面](SURFACE.md) · [制造](MANUFACTURE.md) | [曲面用例](tools/test_surface.py) |
| 审查公差、仿真或刀路 | [形位公差](GDT.md) · [耦合分析](MULTI.md) · [后处理器](POST.md) | [工程分析测试](tools/test_studies.py) |
| 读取已有设计 | [原生格式](NATIVE.md) · [嵌套装配](ASSEMBLY7.md) · [关联图纸](DRAWING7.md) | [独立读取引擎](independent/src) |
| 集成 AI 助手 | [MCP 接入](docs/agents.zh-CN.md) · [53 个工具速查](docs/tool-reference.md) | [工具定义](src/policy.rt) · [协议测试](tools/test_assist.py) |

11 个桌面工作台均支持中文和英文。大部分专项手册仍以中文为主。入门教程、智能体接入流程和工具索引均提供中英文说明。

## 从源码构建

### 准备开发环境

| 组件 | Windows x64 环境要求 |
|---|---|
| 编译和链接 | Visual Studio 2022 Build Tools，包含 MSVC C++ x64 与 Windows SDK。使用已配置 x64 的开发者 PowerShell。 |
| Rust | 稳定版 MSVC 工具链和 Cargo，已测试 Rust 1.95.0。 |
| 几何计算 | CPython 3.11 x64 与 pip。构建脚本准备 `cadquery-ocp-novtk` 和 `cadquery-ocp-proxy`，两者固定为 `8.0.1.2.0`。 |
| 可选测试 | 界面测试使用 Node.js 22 及以上版本。`tools/test_release.py` 需要 Python MCP SDK 1.x。 |
| 构建资源 | 预留数 GB 磁盘空间。优化编译原生文档模块时，建议内存至少为 16 GB。 |

直接使用[安装包](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Windows-x64.zip)无需准备开发工具。标准构建不包含可选的 [SOLIDWORKS 桌面适配器](DESKTOP.md)。

### 获取源码并编译

```powershell
git clone https://github.com/zhangtianruiwork-droid/WAO-CAD.git
Set-Location WAO-CAD
python -B -X utf8 tools/build.py
```

构建脚本会准备运行库、编译计算模块并执行检查，最终生成 `dist\WAO-CAD-7.0-x64.exe`。离线构建前请准备 Cargo 缓存和[指定版本的 wheel 文件](BUILD.md#windows-setup-kit)，再运行 `python tools/build.py --offline --wheels D:\runtime-files`。生成安装器的方法和运行库校验值见[构建手册](BUILD.md)。

## 运行测试

在仓库根目录运行对应模块的检查。两组界面测试使用模拟 DOM，无需安装 npm 依赖。

```powershell
cargo test --locked --release
cargo test --locked --release --manifest-path independent/Cargo.toml
cargo test --locked --release --manifest-path desktop/Cargo.toml
node tools/test_native_ui.mjs
node tools/test_quality_ui.mjs
```

构建好便携程序后，可以运行几何和集成检查。各脚本会建立隔离的项目目录。

```powershell
$exe = '.\dist\WAO-CAD-7.0-x64.exe'
python -B -X utf8 examples/verify_gallery.py $exe
python -B -X utf8 tools/test_showcase.py $exe
python -B -X utf8 tools/test_assist.py $exe
```

[Windows CI](.github/workflows/ci.yml) 运行 Rust 与界面检查。实包几何测试、原生样件测试和控制器离线检查有各自的环境要求。[验收报告](ACCEPTANCE.md)分别记录了公开发行版、早期隔离 Windows 环境和原厂软件复核的测试范围。

## 常见问题

| 现象 | 排查方法 |
|---|---|
| 安装器提示 EXE 已存在 | 解压到新的可写目录。安装器会保护已有程序，可以保留旧版。 |
| 内网无法下载运行库 | 按[离线安装说明](BUILD.md#windows-setup-kit)准备三份原文件，保留文件名并逐一核对 SHA-256。 |
| AI 查不到桌面项目 | 确认两个进程使用相同的 Windows 用户与 `WAO_HOME`。修改环境后需重新启动连接器。 |
| 保存时返回 `REVISION_CONFLICT` | 读取最新版本，把修改合并到完整特征列表，重新预览后使用最新 `base` 提交。 |
| 加厚后通孔变成盲孔 | 检查切除的起始高度与深度。涉及原生拓扑变化时，核对[变体要求](NATIVE.md)。 |

[返回中文目录 ↑](#中文目录)

## 一起完善 WAO CAD

**[选择第一项贡献](docs/contribute.md#第一次参与-wao-cad)**　可在线校对一个术语、验证夹座改孔体积，或分享一次只读 MCP 建模记录。每项都附有步骤和验收条件。欢迎使用中文或英文提交 Issue 和 Pull Request。

- **机械设计师**可以[报告可复现的建模问题](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml)，请附上单位、约束和首次出错的版本。
- **开发者**可以[为开口夹座补充一次修改和 STEP 回读测试 · #1](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1)。
- **AI 工作流作者**可以[分享一份只读 MCP 客户端配置和试用记录 · #2](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2)。

请勿公开客户图纸、凭据和制造机密。[贡献指南](CONTRIBUTING.md) · [安全政策](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md) · [提出新功能](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml)

WAO CAD 原创代码采用 **[MIT 许可证](LICENSE)**，第三方组件保留各自许可。感谢 Open CASCADE、CadQuery OCP、cadmpeg、Rust、Rattle、Python、Three.js、Lucide、WebView2 绑定、MCP 和 Blender，也感谢 Sculta Rattle 带来的早期启发。详见[开源项目致谢](THIRD_PARTY.md)与[完整依赖清单](licenses/DEPENDENCIES.md)。
