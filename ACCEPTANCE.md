# Validation notes · WAO CAD 7.0

## Current public build

Tested on Windows x64. The development machine has SOLIDWORKS installed. The standard setup kit contains no SOLIDWORKS desktop bridge or interop assemblies. Keep these results separate from the earlier virtual machine run below.

| Check | Result |
|---|---|
| Windows setup | The download path and the local `--offline` path assembled byte-identical executables, including in a folder with Chinese characters and spaces. |
| Rust release tests | 29 host tests, 4 document-engine tests and 1 desktop-host test passed. |
| UI contract tests | The native document and inspection panels passed their simulated DOM checks. These tests cannot certify every desktop interaction. |
| [Pulley example](examples/pulley_roundtrip.py) | Two saved versions, two STEP verifications. P0001 measured 184,162.910872 mm³. P0002 measured 177,807.468934 mm³. The measured difference agreed with the analytic removal of two cylinders. |
| Standalone native documents | The WAO executable assembled by the public setup helper passed `tools/test_v7.py` with the synthetic fixture suite. It covered 8 part outcomes, one assembly and one linked drawing. The two historical logs below cover a different executable. |
| MCP | 21 native tool calls across three projects, including four edits, a stale base, a denied read-only write and fresh process verification. No model provider was needed. |
| Runtime | Official Windows embedded CPython 3.11.9, cadquery-ocp-novtk and cadquery-ocp-proxy 8.0.1.2.0. See [installation inputs](BUILD.md). |

The setup helper in the release kit has SHA-256 `807114857fba417b96e3f75cdfcf2665291bbd8bd5f18b9789da65419733fad6`. The portable EXE assembled from the pinned archives in this test has SHA-256 `f8c3a26169af394d8a223acc0b8192a019db78b5bbecbfdae1953fcdaec7c391`. Building with your development Python or a different Rust toolchain can produce a different file.

## Historical native document study

The project was originally developed under the working name **AXIS CAD**. The two records below refer to the earlier AXIS 7.0 prototype with SHA-256 `a7c2df304bb926df395e9ae0dc4cea3234fce5756711422ff2e3b26c02629a51`. The executable, build environment and OCP package have since changed. This evidence is provided for comparison. It does not certify the new WAO installer in the same clean environment.

- [Isolated Windows report](docs/validation/final-evidence.json) records 12 synthetic document sets. The guest ran Microsoft Validation OS x64 10.0.26100.10068 under QEMU, with no network, shared folders, Wine or installed SOLIDWORKS. Of 52 invocations, 48 were successful operations, 3 were expected refusals, and 1 read the version. Each edited document was reopened from a fresh project root with only its required native references.
- [Independent reference readback](docs/validation/sw-reference.json) records a subsequent check of the 12 sets on a licensed SOLIDWORKS 2026 machine. Each set opened with zero warnings and was force-rebuilt. Compare the saved document hashes across the two logs. The reference report's `evidence_sha256` identifies the exact input report.
- The isolated guest tested command-line operations. It did not exercise a retail Windows desktop, WebView2 or a physical GPU. The [online cutaway](https://zhangtianruiwork-droid.github.io/WAO-CAD/) shows precomputed meshes from a separate synthetic Wave test. It does not run the modeling kernel in the browser.

## Limits that matter for engineering

| Scenario | Tested scope and known limits |
|---|---|
| Topology | On a spline extrusion, a 14 mm cut switches from through to blind as stock grows from 12 to 16 mm. The new face needs a same-family topology variant. A previous version can supply an earlier topology. Arbitrary face creation, trimmed surfaces and resilient reference mapping remain open. |
| Assembly | A three-level example expanded 18 instances. A constrained edit moved 15. Native writes are limited to supported rigid groups, translations and specific plane mates. Flexible subassemblies, arbitrary rotation and general six-degree-of-freedom mating remain open. |
| Drawing | Tests cover selected two-view rectangular plate layouts and existing bilateral or symmetric tolerances. A combined edit changed the nominal thickness to 17 mm and the limits to 16.71–17.31 mm. Other views, annotations, GD&T, BOMs and thumbnails may stay stale or be unsupported. |
| Fidelity | Equal volume does not prove equal topology or preserve design intent. In an eight-part predecessor check, the largest absolute difference against the reference application's precision-level-2 volume was 0.10238417 mm³. Private records and plug-in data have no blanket preservation guarantee. |
| Analysis and CAM | Numerical experiments and offline toolpath review only. Check convergence, units, loads, tolerances, fixtures and controls independently. No production qualification or machine commissioning has been performed. |

The native fixture development tools are included. Proprietary CAD installations, Microsoft validation media, source workspaces and native binary drawings are excluded. Do not submit production drawings in issues. See [CONTRIBUTING.md](CONTRIBUTING.md) for synthetic cases that make a useful regression test.
