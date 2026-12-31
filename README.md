<p align="center"><a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/"><img src="docs/assets/hero.svg" width="100%" alt="WAO CAD — Parametric CAD for AI agents"></a></p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/latest"><strong>Download for Windows</strong></a>　·　
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/"><strong>Explore a 3D cutaway</strong></a>　·　
  <a href="README.zh-CN.md"><strong>简体中文</strong></a>　·　
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/license-MIT-17445e"></a>
  <img alt="Windows x64" src="https://img.shields.io/badge/Windows-x64-17445e">
  <a href="docs/agents.md"><img alt="Model Context Protocol" src="https://img.shields.io/badge/MCP-stdio-c64a13"></a>
</p>

**WAO CAD** is a local-first parametric CAD workbench for engineers and AI agents. Ask an agent to change a hole pattern, inspect the editable feature tree, and check the volume of the exported STEP file. Every saved revision stays available for review.

The **7.0 engineering preview** runs on Windows x64. The workbench UI is currently in Simplified Chinese. The CLI and MCP server accept structured JSON. You can model offline without a model provider or a SOLIDWORKS installation.

## One design change you can verify

> Change the pulley from six web holes to eight. Keep the Ø17 mm cutter, pitch circle, keyway and hub holes unchanged. Show the volume difference before I approve the revision.

![Pulley drawings comparing six and eight web holes on the same pitch circle](docs/assets/pulley.svg)

The [pulley](examples/pulley.json) has four features. Only the second feature's pattern count changes the geometry. Two additional Ø17 mm holes through a 14 mm web should remove **6,355.442 mm³**. The [runnable example](examples/pulley_roundtrip.py) checks that number against the solid, reopens each STEP export and checks the revision history.

```powershell
# From a source checkout, with Python 3.11+ for this optional example
python examples/pulley_roundtrip.py C:\Apps\WAO-CAD-7.0-x64.exe --out .\pulley-output
```

| Revision | Web holes | Solid volume | STEP readback |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | Passed |
| P0002 | 8 | 177,807.468934 mm³ | Passed |

The example creates a fresh workspace. Use a new output directory on each run. Normal desktop and MCP use do not require a system Python installation.

## Start on Windows

1. Download the **[Windows setup kit](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/latest)** and extract it to a writable folder.
2. Run `WAO-CAD-Setup-x64.exe` and approve the one-time runtime download. Setup fetches Python and two OCP packages directly from their upstream hosts and checks pinned SHA-256 digests.
3. Open `WAO-CAD-7.0-x64.exe`. In **零件工作台 → 新建**, import the built-in example parts and assembly. To use only the local API, start with `--mcp-readonly`.

Keep untrusted files out of your working directory. The preview is unsigned. [Offline setup and source build](BUILD.md) · [Chinese workbench guide](GUIDE.zh-CN.md) · [Test scope](ACCEPTANCE.md)

## Connect your agent

Use an MCP client that can launch a local stdio process. Replace the path with your own.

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

Start by asking the agent to **list projects, describe a feature and preview an edit**. Read-only mode exposes 36 tools. The full `--mcp` mode exposes 53, including writes that can run without a desktop confirmation. Use it with trusted clients. Check your client's data policy before connecting a cloud model.

[Agent guide and tested tool sequence →](docs/agents.md)

## What you can work on

| Area | Available in the preview | Current boundary |
|---|---|---|
| **Parts** | Sketch constraints, extrusion, revolution, patterns, blends, STEP readback and revision history | Imported STEP solids do not bring their source feature history |
| **Native documents** | Selected SLDPRT, SLDASM and SLDDRW records, versioned saves and cache checks | Topology changes need a matching variant or a suitable prior revision |
| **Assemblies** | Nested instances, rigid groups, supported plane mates, motion studies and BOM | Native writeback is limited to supported translations and constraints |
| **Drawings** | Linked front and top views, existing dimensional tolerances, derived SVG and DXF | Native refresh covers specific plate layouts |
| **Engineering** | Surface checks, GD&T screening, coupled studies and three-axis toolpath review | Experimental analysis. No machine or production certification |

Read the [native file matrix](NATIVE.md), [assembly notes](ASSEMBLY7.md), [drawing notes](DRAWING7.md) and [known limits](ACCEPTANCE.md) before editing an engineering file. Work on copies. WAO CAD is independent of Dassault Systèmes and does not promise lossless round trips for arbitrary SOLIDWORKS documents.

## How it fits together

- The [Rust host](src) serves the desktop, CLI, loopback API and MCP tools. The [native worker](independent/src) reads and updates supported records.
- [Rattle](https://github.com/anthropics/rattle) Rust-dialect modules implement modeling and engineering rules. The Windows build compiles their Rust bodies with `rustc`. No formal verification is claimed.
- The [geometry worker](engine) uses Python, OCP and Open CASCADE for solids and STEP. [Three.js](https://threejs.org/) powers the [viewport](web).

## Build it with us

We welcome small, reproducible contributions in English or Chinese. A useful first PR could add a failing sketch, a measured STEP regression or a clearer label for a modeling control.

[Report a modeling bug](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml) · [Improve the agent workflow](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=02-agents.yml) · [Propose a feature](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml) · [Contribution guide](CONTRIBUTING.md)

Please use synthetic parts in public issues. Keep client drawings, credentials and proprietary manufacturing data private. [Security policy](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md)

## License and credits

WAO CAD's original code is released under the **[MIT License](LICENSE)**. Third-party components keep their respective licenses.

Thank you to the teams behind **Open CASCADE, CadQuery OCP, cadmpeg, Rust, Rattle, Python, Three.js, Lucide, WebView2 bindings and MCP**, and to **Sculta Rattle** for early inspiration. The [credits and notices](THIRD_PARTY.md) and [full dependency inventory](licenses/DEPENDENCIES.md) cover the additional libraries, build tools and validation projects.
