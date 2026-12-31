# Built with open source

WAO CAD uses **[Open CASCADE Technology](https://github.com/Open-Cascade-SAS/OCCT/tree/V8_0_1)** for precise geometry and STEP exchange, **[cadmpeg](https://github.com/cadmpeg/cadmpeg)** to interpret native CAD records, and **[Three.js](https://threejs.org/)** to show the result. Thank you to the maintainers, reviewers and contributors who make this work possible.

WAO CAD’s original code is available under the [MIT License](LICENSE). Third-party code, assets, data and tools keep their own licenses. The [dependency inventory](licenses/DEPENDENCIES.md) lists the 175 external Rust package versions across the three lockfiles, the components inside the geometry wheel and the earlier test platform packages.

## What ships in the repository and Windows setup

| Project | Contribution | Attribution |
|---|---|---|
| [Rust](https://www.rust-lang.org/) and [Cargo](https://github.com/rust-lang/cargo) | Desktop host, parameter and feature logic, native document operations, local API and packaging | [Standard library notices](licenses/COPYRIGHT-library.html) · [Cargo dependency notices](licenses/rust-notices.txt) |
| [cadmpeg](https://github.com/cadmpeg/cadmpeg/tree/8a47b6facc5a291fb27eadbb8d963167edb55ae5) 0.7.19 | SOLIDWORKS document decoding, intermediate representation and Parasolid data. The native worker directly uses `cadmpeg-codec-sldprt`, `cadmpeg-ir` and `cadmpeg-parasolid`. | [Apache 2.0](licenses/cadmpeg-Apache-LICENSE.txt) |
| [windows-rs](https://github.com/microsoft/windows-rs) and [webview2-rs](https://github.com/wravery/webview2-rs) | Windows and WebView2 COM bindings | [Crate notices](licenses/rust-notices.txt) · [WebView2 bindings MIT](licenses/webview2-rs-MIT.txt) |
| [Microsoft WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3800.47) 1.0.3800.47 | Native loader linked by the MSVC build. The installed browser runtime is a separate Microsoft product. | [Loader license](licenses/WebView2Loader-LICENSE.txt) · [Notices](licenses/WebView2Loader-NOTICE.txt) |
| [Three.js](https://github.com/mrdoob/three.js/tree/r180) 0.180.0 | Viewport renderer, camera controls and OrbitControls | [MIT](web/LICENSE-three.txt) |
| [Lucide](https://github.com/lucide-icons/lucide) 0.544.0 and [Feather](https://github.com/feathericons/feather) | Interface icons, including work originating in Feather | [ISC and MIT](web/LICENSE-lucide.txt) |
| [esbuild](https://github.com/evanw/esbuild) 0.25.10 | Bundles the [frontend imports](web/dependencies.mjs) into `web/vendor.js` | [MIT](licenses/esbuild-MIT.txt) |

Other direct Rust dependencies include [serde_json](https://github.com/serde-rs/json), [tiny_http](https://github.com/tiny-http/tiny-http), [ureq](https://github.com/algesten/ureq), [url](https://github.com/servo/rust-url), [sha2](https://github.com/RustCrypto/hashes), [lzma-rust2](https://github.com/hasenbanck/lzma-rust2), [crc32fast](https://github.com/srijs/rust-crc32fast), [base64](https://github.com/marshallpierce/rust-base64), [roxmltree](https://github.com/RazrFalcon/roxmltree), [memchr](https://github.com/BurntSushi/memchr) and [flate2](https://github.com/rust-lang/flate2-rs). Their exact versions, upstream license expressions and platform coverage appear in the inventory.

## What setup obtains on your computer

The Windows setup kit contains the application and its workers. It obtains three upstream archives from Python.org and PyPI, or reads them from a local cache. [The setup helper](tools/setup.rs) verifies each SHA-256 digest before extraction. [Local assembly](tools/assemble_portable.py) packages the runtime with the application on your machine.

| Package | Role | Upstream terms and source |
|---|---|---|
| [CPython 3.11.9 for Windows x64](https://www.python.org/downloads/release/python-3119/) | Embedded interpreter and standard library | [PSF and bundled licenses](https://github.com/python/cpython/blob/v3.11.9/LICENSE) · [CPython source](https://github.com/python/cpython/tree/v3.11.9) |
| [cadquery-ocp-novtk 8.0.1.2.0](https://pypi.org/project/cadquery-ocp-novtk/8.0.1.2.0/) | CadQuery OCP Python bindings and OCCT 8.0.1 shared libraries, without VTK | [OCP Apache 2.0](licenses/OCP-Apache-LICENSE.txt) · [LGPL 2.1](licenses/LICENSE_LGPL_21.txt) · [OCCT exception](licenses/OCCT_LGPL_EXCEPTION.txt) |
| [cadquery-ocp-proxy 8.0.1.2.0](https://pypi.org/project/cadquery-ocp-proxy/8.0.1.2.0/) | Version marker required by the OCP wheel | [Apache 2.0](licenses/OCP-Apache-LICENSE.txt) |

The CPython distribution carries its own `LICENSE.txt` and third-party notices. Its runtime includes components from [OpenSSL](https://www.openssl.org/), [SQLite](https://www.sqlite.org/), [Expat](https://libexpat.github.io/), [libffi](https://github.com/libffi/libffi), [mpdecimal](https://www.bytereef.org/mpdecimal/), [bzip2](https://sourceware.org/bzip2/), [XZ Utils](https://tukaani.org/xz/), [zlib](https://zlib.net/) and the [Unicode Consortium](https://www.unicode.org/). Microsoft Visual C++ runtime files retain their own terms.

The [CadQuery OCP](https://github.com/CadQuery/OCP) wheel includes its upstream `NOTICE`, `LICENSE`, `THIRD-PARTY-NOTICES.txt`, `CORRESPONDING-SOURCE.txt`, `BUILD-MANIFEST.txt` and component licenses under `cadquery_ocp_novtk/`. These identify the OCCT source tag and patch, [build recipe](https://github.com/CadQuery/ocp-build-system/tree/787f710d0b701fecf2676abc0bd71386e5db8796), [conda-forge](https://conda-forge.org/) packages, [pybind11](https://github.com/pybind/pybind11), [RapidJSON](https://github.com/Tencent/rapidjson) and the image, font and compression libraries. The wheel was prepared with [delvewheel](https://github.com/adang1345/delvewheel).

**Redistributing the locally assembled application** requires reviewing the terms of the additional runtime packages. Keep the notices and corresponding-source information with the binaries. Check the source availability and replacement requirements in the applicable licenses, including the LGPL terms for OCCT and LibRaw, for the exact versions and modifications you distribute.

## Languages, protocols and prior work

- [Anthropic Rattle](https://github.com/anthropics/rattle) provides the Rust dialect used in the `.rt` files. The default Windows build compiles their Rust-compatible bodies with `rustc`. The [experimental contract project](engine/check/README.md) targets a separate Rattle workspace with [Bazel](https://bazel.build/) and [Bazelisk](https://github.com/bazelbuild/bazelisk). This build makes no claim of formal verification.
- [Sculta Rattle](https://github.com/ShuaixinHuang/sculta-rattle) and the [Forma / Sculta](https://github.com/wrong-nebula/sculta) lineage inspired the early geometry investigation. Their [source attribution](https://github.com/ShuaixinHuang/sculta-rattle/blob/main/NOTICE.md) describes the GPL-licensed work. Neither project is bundled or linked by WAO CAD.
- The [Model Context Protocol](https://github.com/modelcontextprotocol/modelcontextprotocol) defines the tool interface. [MCP’s Python SDK](https://github.com/modelcontextprotocol/python-sdk) exercises it during integration tests. [Ollama](https://github.com/ollama/ollama) is one possible local inference service. Users choose and install their own model and client.
- [Grbl](https://github.com/gnea/grbl/tree/40eb439bf2afc4c6f3003836c396e183ba72c45b) and [LinuxCNC](https://github.com/LinuxCNC/linuxcnc) provide controller dialect references. The optional [offline parser check](tools/build_grbl_check.py) uses a separate checkout of Grbl 1.1h. The generated test parser and firmware stay outside the application.

## Build, artwork and test tools

The [Python tool inventory](licenses/DEPENDENCIES.md#optional-python-tools) lists the SDK and transitive packages from the development environments.

| Purpose | Projects |
|---|---|
| Build, installation and CI | [Git](https://git-scm.com/), [Node.js](https://nodejs.org/), [npm](https://github.com/npm/cli), [pip](https://github.com/pypa/pip), [PowerShell](https://github.com/PowerShell/PowerShell), [curl](https://curl.se/), [libarchive / bsdtar](https://www.libarchive.org/), [actions/checkout](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1) and [GitHub runner images](https://github.com/actions/runner-images) |
| Gallery renders | [Blender](https://www.blender.org/) 5.3.1 and [Cycles](https://www.cycles-renderer.org/) rendered the STL meshes exported by WAO CAD. No Blender runtime or external models are included. |
| Optional artwork generation | [resvg-py 0.5.0](https://github.com/baseplate-admin/resvg-py) and [resvg](https://github.com/linebender/resvg) for SVG rendering. [PyMuPDF](https://github.com/pymupdf/PyMuPDF) and [MuPDF](https://mupdf.com/) are used only by the optional icon regeneration path. |
| Isolated guest checks | [QEMU](https://www.qemu.org/), [wimlib](https://wimlib.net/), [7-Zip](https://www.7-zip.org/), [pycdlib](https://github.com/clalancette/pycdlib), [pyfatfs](https://github.com/nathanhi/pyfatfs), [Pillow](https://python-pillow.org/), [PyFilesystem2](https://github.com/PyFilesystem/pyfilesystem2), [appdirs](https://github.com/ActiveState/appdirs), [six](https://github.com/benjaminp/six) and [setuptools](https://github.com/pypa/setuptools) |
| Historical test tooling | [MSYS2](https://www.msys2.org/), [Debian](https://www.debian.org/), [Linux](https://kernel.org/), [Wine](https://www.winehq.org/), [BusyBox](https://busybox.net/) and [Requests](https://requests.readthedocs.io/). See the [earlier test package list](licenses/DEPENDENCIES.md#archived-test-environment). |

Windows, Visual Studio, the Windows SDK, Microsoft Edge WebView2 Runtime and Microsoft Validation OS have separate Microsoft terms. The optional desktop adapter and reference checks require a separately licensed SOLIDWORKS installation. The public setup contains no SOLIDWORKS binaries or Windows test images. Product names identify interoperability targets and imply no endorsement.

## Updating this record

When changing a dependency, update its lockfile or artifact digest, the [inventory](licenses/DEPENDENCIES.md) and any bundled license or notice. Check the license files inside the actual release artifacts. The Rust packaging step collects crate-level notices. Separate notices in this repository cover workspace-level licenses and the native WebView2 loader.
