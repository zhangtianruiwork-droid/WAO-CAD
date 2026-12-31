# Contributing to WAO CAD

Bring a small design problem and a way to measure the result. A sketch with three dimensions, a clearer Chinese translation, or a failing test for an AI tool can each make the next release better.

欢迎使用中文或英文参与。第一次贡献可以从复现一个尺寸偏差、改进一个报错提示或补充一条测试开始。请用自行构造的样件，保留企业图纸和内部数据在本机。

[Report a bug](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml) · [Report an AI integration issue](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=02-agents.yml) · [Propose a feature](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml)

**[Choose a first contribution](docs/contribute.md)** · **[第一次参与](docs/contribute.md#第一次参与-wao-cad)** · [Report a translation or layout problem / 反馈译文](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=04-language.yml)

## Start with one change

| Interest | Starting point | A useful contribution |
| --- | --- | --- |
| Mechanical design | [Pulley example](examples/pulley.json) | Change the hole pattern and check the pitch radius and spacing after export. |
| Native documents | [Document engine](independent/src) | Reduce a failed round trip to a synthetic part and compare measurements after reopening. |
| AI tooling | [Tool catalog](src/catalog.rs) | Add a case for a stale revision or a request that read-only mode should reject. |
| Interface | [Workbench](web) | Improve a unit label, keyboard control or error message and test the affected interaction. |
| Engineering | [Engineering modules](src) | Compare a calculation with a hand calculation. State the units, assumptions and acceptable error. |

Please search [existing issues](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues) before opening one. For a format change or new dependency, describe the use case and compatibility impact early so others can review the approach.

## Run a focused check

Fork the repository, branch from `main` and run commands from the repository root. The workbench contract tests use synthetic data and a simulated DOM. With Node.js 22 or newer, they run without an npm install, a CAD application or an API key.

```sh
node tools/test_native_ui.mjs
node tools/test_quality_ui.mjs
```

The Rust checks run on Windows x64 with the MSVC toolchain and Windows SDK. Run the command for the component you changed.

```powershell
cargo test --locked --release
cargo test --locked --release --manifest-path independent/Cargo.toml
cargo test --locked --release --manifest-path desktop/Cargo.toml
```

These are the [CI checks](.github/workflows/ci.yml). To build an executable with its geometry runtime, follow the [build guide](BUILD.md). The build scripts compile the Rust dialect of the `.rt` files. Edit the source files directly and leave generated copies out of the patch.

## Show what changed

1. **Give a reproducible input.** Use synthetic geometry you can publish. A short sequence of commands or feature definitions is often enough. Remove identifying dimensions, title blocks, hidden metadata, private URLs, credentials and local paths.
2. **Check the saved result.** For geometry changes, report measurements with units before and after the edit. Reopen the exported documents in a fresh project with the required references. For rejected edits, check that the previous version is intact.
3. **Describe the test environment.** Distinguish a simulated UI test, an independent engine run and an external CAD application's readback. State which checks you could not run. For AI tools, prefer synthetic requests and offline responses.
4. **Open a focused pull request.** Explain the user-visible effect, link any related issue and attach the relevant test output. Keep runtime folders, project archives, private drawings and machine programs out of the diff.

Please follow the [community guidelines](CODE_OF_CONDUCT.md). Use the [security policy](SECURITY.md) for sensitive reports. Submit original work under the project's [MIT license](LICENSE) and preserve the terms and attribution of third-party material. Document any added dependencies in [THIRD_PARTY.md](THIRD_PARTY.md).
