# Building and installing WAO CAD

Windows x64 · engineering preview 7.0.2

The [release kit](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/latest) contains the compiled WAO host, workers, web assets and notices. It lets you build a portable executable locally without installing developer tooling. The desktop UI supports English and Simplified Chinese. Save edits, then select **English** or **中文** in the toolbar. The language preference lives in `ui-language` under `WAO_HOME`, outside the project tree. Delete only that preference file to restore automatic detection. The local HTTP view also accepts `?lang=en` or `?lang=zh` as a one-page preview.

## Windows setup kit

Extract the kit to a writable folder. Run `WAO-CAD-Setup-x64.exe` and type `y` to download the runtime. Windows must have its built-in `curl.exe` and `tar.exe` in System32. Keep at least 1 GB free for staging and first launch. Setup checks SHA-256 before extraction, preserves the upstream license files and creates `WAO-CAD-7.0-x64.exe` beside the installer. It refuses to replace an existing application. Start the new EXE manually. The application unpacks a private runtime under the current user account. WebView2 is recommended for the desktop.

The setup and application are unsigned. Check the release checksums and your organization's software policy. No admin rights are needed. You can check the installation from PowerShell.

```powershell
.\WAO-CAD-7.0-x64.exe --version | Out-String
'{}' | .\WAO-CAD-7.0-x64.exe --call studio_list | ConvertFrom-Json
```

For an offline workstation, download the exact files below on a connected machine and transfer them to one folder, keeping the filenames. Use `.\WAO-CAD-Setup-x64.exe --offline D:\runtime-files`. This skips all download steps. The [setup source](tools/setup.rs) pins the URLs and hashes.

| Artifact | SHA-256 |
|---|---|
| [python-3.11.9-embed-amd64.zip](https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip) | `009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b` |
| [cadquery_ocp_novtk-8.0.1.2.0-cp311-cp311-win_amd64.whl](https://files.pythonhosted.org/packages/02/21/6fb80e2f962e8e855ec023ff63dea027be9cce857cb917ca89342a7c7f6d/cadquery_ocp_novtk-8.0.1.2.0-cp311-cp311-win_amd64.whl) | `9d2b820e4673baef7e5be7a4f25cc3df25b57620b9ef1d489a11578a33c1f764` |
| [cadquery_ocp_proxy-8.0.1.2.0-py3-none-any.whl](https://files.pythonhosted.org/packages/7c/1f/768382eec43bdf998f9759bec6250a5eacfb34bca65ea6d657b2ae77f0d0/cadquery_ocp_proxy-8.0.1.2.0-py3-none-any.whl) | `8b72d2a3c70d4da65e076dab6b526cce754a6f8a63c1c6881954ae034299be8c` |

The locally assembled application contains additional third-party software. Read [upstream notices and redistribution notes](THIRD_PARTY.md) before redistributing that file.

## Developer build

Use a fresh Windows checkout, Visual Studio 2022 x64 Native Tools Command Prompt or Developer PowerShell, MSVC C++ build tools, Windows SDK, Rust stable MSVC (tested with 1.95.0), and a complete x64 CPython 3.11 installation with pip. The native document dependencies use substantial memory during an optimized build. Reserve several GB of disk space and preferably 16 GB RAM or more.

```powershell
git clone https://github.com/zhangtianruiwork-droid/WAO-CAD.git
Set-Location WAO-CAD
python -B -X utf8 tools/build.py
```

The build fetches locked crate versions and the two pinned wheels, compiles the Rust and Rust-dialect workers, tests the local runtime and writes `dist/WAO-CAD-7.0-x64.exe`. With a populated Cargo cache, use `python tools/build.py --offline --wheels D:\runtime-files`. A pre-existing runtime is reused and tested. To change versions, start with a clean checkout. The development build uses the installed Python standard library, while the installer uses the official embeddable ZIP. Their digests will differ.

To build the Windows setup helper, first complete the default build **without** the optional desktop adapter. Use the default Cargo target directory.

```powershell
cargo rustc --example wao-setup --features setup --locked --release --offline -- -C target-feature=+crt-static
Copy-Item target\release\examples\wao-setup.exe dist\WAO-CAD-Setup-x64.exe
```

The helper embeds the compiled host and `target/core.lzma`. It assembles the runtime using [this script](tools/assemble_portable.py). Put the helper in an empty writable directory with `LICENSE`, `THIRD_PARTY.md`, the `licenses` folder and the license files from `web`. Keep `dist`, `runtime`, `wheels`, private projects and external test fixtures out of Git.

## Check a change

```powershell
cargo test --release --locked
cargo test --release --locked --manifest-path independent/Cargo.toml
cargo test --release --locked --manifest-path desktop/Cargo.toml
node tools/test_native_ui.mjs
node tools/test_quality_ui.mjs

$exe = 'dist/WAO-CAD-7.0-x64.exe'
python -B -X utf8 examples/pulley_roundtrip.py $exe
python -B -X utf8 tools/test_showcase.py $exe
python -B -X utf8 tools/test_assist.py $exe
```

Node 22+ is used for the two UI tests. `tools/test_release.py` also requires the MCP Python SDK 1.x in a developer virtual environment. This SDK is not required by the executable.

### Optional reference checks

[Native tests](tools/test_v7.py) and [native MCP tests](tools/test_mcp7.py) require a separate synthetic fixture set. Real native reference files and proprietary interop assemblies are not part of the repository. On a licensed Windows reference machine, the `tools/fixture_*` sources illustrate how those fixtures were created. Review the scripts before running them, close unrelated CAD sessions, and use disposable test files. Supply a fresh destination to the tests.

```powershell
python -B -X utf8 tools/test_v7.py $exe native-examples/v7 target/native-trial
python -B -X utf8 tools/test_mcp7.py $exe native-examples/v7 target/mcp.json
```

`python tools/build.py --with-sw` builds the separate desktop adapter with locally installed SOLIDWORKS interop assemblies and the .NET Framework C# compiler. Use a separate checkout. This option may require additional vendor permissions and is excluded from the public kit. See the [adapter guide](DESKTOP.md) and [validation notes](ACCEPTANCE.md).

## Test the two interface languages

The Rust build compiles the [English catalogs](locales) against the Chinese workbench sources. To check both sets of assets, language persistence, API isolation, and part names across a restart, run the following with Python 3.11+ and Node.js 22+.

```powershell
python -B -X utf8 tools/test_languages.py dist/WAO-CAD-7.0-x64.exe
```
