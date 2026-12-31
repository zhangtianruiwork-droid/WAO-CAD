"""Experimental WAO Rattle build for an already bootstrapped x86-64 Linux workspace.

Usage: python3 -B build_native.py /path/to/anthropics/rattle/rattle [--replace]

Pass the inner workspace containing bazel/rules.bzl. The three source files
retain their Rust-dialect header. Native compilation has NOT been tested on
the Windows demo machine. Smoke tests are not proofs of design correctness.
For the independent design-rule checker, use check/build_native.py.
"""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
NAMES = ("design", "intent", "metrology")
DEFAULT = (110, 14, 86, 8, 9, 40, 54, 12, 2, 28, 27.9, 0, 60, 0.02, 0.1, 0.05, 0)


def run(exe, *args):
    result = subprocess.run([str(exe), *map(str, args)], cwd=exe.parent, check=True,
                            capture_output=True, timeout=10)
    return json.loads(result.stdout)


def smoke(staged):
    def require(condition, name):
        if not condition:
            raise RuntimeError(f"Candidate failed smoke check: {name}")

    plan = run(staged["design"], *DEFAULT, 0, 0, 0)
    require(plan["protocol"] == 1 and plan["unit"] == "mm", "plan format")
    require(plan["disc"] == [110, 0, 14] and plan["boss"] == [54, 14, 12], "flange")
    require(len(plan["holes"]) == 8 and plan["holes"][0] == [43, 0, 9, -1, 16], "bolt circle")
    require(plan["body"] == [40, 0, 26] and plan["shaft"][-1] == [0, 54], "sleeve / shaft")
    require(plan["mates"]["dof"] == 1 and len(plan["features"]) == 10, "features and mates")
    track = plan["motion"]["samples"]
    require(len(track) == 73 and track[-1][:2] == [1, 360], "motion")
    weights = run(staged["design"], *DEFAULT, 1000, 1000, 1000)
    require(math.isclose(weights["total_g"], 24.5, abs_tol=1e-10), "BOM weights")

    patch = run(staged["intent"], "把孔数改为 10，厚度改为 16 mm")
    require(patch == {"count": 10, "thickness": 16}, "Chinese edit")
    patch = run(staged["intent"], "set hole count to 6, thickness to 12 mm")
    require(patch == {"count": 6, "thickness": 12}, "English edit")

    gauge = run(staged["metrology"], 30, 40, -10, 40, 100, 50, 1000)
    require(gauge["ok"] is True and gauge["actual_position"] == 0.1
            and gauge["actual_runout"] == 0.05, "tolerance boundary")
    over = run(staged["metrology"], 31, 40, -10, 41, 100, 50, 1000)
    require(over["ok"] is False and not over["position_ok"] and not over["runout_ok"],
            "out-of-tolerance readings")


def stage_sources(package):
    labels = []
    for name in NAMES:
        target = package / name
        (target / "src").mkdir(parents=True)
        source = HERE / f"{name}.rt"
        if source.read_text(encoding="utf-8").splitlines()[0] != "#![dialect(Rust)]":
            raise ValueError(f"Unexpected source header: {source}")
        shutil.copyfile(source, target / "src/main.rt")
        (target / "BUILD.bazel").write_text(
            'load("//bazel:rules.bzl", "rattle_binary")\n'
            'rattle_binary(\n'
            f'    name = "axis_{name}",\n'
            '    deps = ["//library/std"],\n'
            ')\n', encoding="utf-8")
        labels.append(f"//{package.name}/{name}:axis_{name}")
    return labels


def install(staged, destinations, replace):
    # Stage on the destination filesystem. Hard links fail atomically if a
    # destination already exists, even if it appeared while Bazel was running.
    installed = []
    try:
        for name in NAMES:
            src, dest = staged[name], destinations[name]
            backup = None
            if replace and os.path.lexists(dest):
                if not dest.is_file() or dest.is_symlink():
                    raise ValueError(f"Refusing to replace a non-regular path: {dest}")
                backup = src.with_suffix(".previous")
                os.link(dest, backup)
                os.replace(src, dest)
            else:
                os.link(src, dest)
            installed.append((dest, backup))
    except BaseException:
        for dest, backup in reversed(installed):
            if backup is None:
                dest.unlink()
            else:
                os.replace(backup, dest)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("workspace", type=Path, help="Inner, bootstrapped Rattle Bazel workspace")
    parser.add_argument("--replace", action="store_true", help="Replace existing regular *-native binaries")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != "x86_64":
        parser.error("The upstream compiler requires x86-64 Linux.")
    root = args.workspace.resolve()
    if not (root/"bazel/rules.bzl").is_file() or not (root/"library/std").is_dir():
        parser.error("Select the inner Rattle workspace containing bazel/rules.bzl and library/std.")
    if not shutil.which("bazel"):
        parser.error("Bazelisk must be available as bazel.")
    destinations = {name: HERE / f"{name}-native" for name in NAMES}
    for dest in destinations.values():
        if os.path.lexists(dest) and not args.replace:
            parser.error(f"{dest} exists. Use --replace explicitly to update.")
    print("Experimental native build. Output checks cannot establish CAD correctness.", flush=True)
    with tempfile.TemporaryDirectory(prefix="axis_workers_", dir=root) as tmp:
        pkg = Path(tmp)
        labels = stage_sources(pkg)
        subprocess.run(["bazel", "build", *labels], cwd=root, check=True)
        bin_dir = subprocess.check_output(["bazel", "info", "bazel-bin"], cwd=root, text=True).strip()
        with tempfile.TemporaryDirectory(prefix="axis_candidates_", dir=HERE) as out:
            staged = {name: Path(out) / f"{name}-native" for name in NAMES}
            for name, path in staged.items():
                shutil.copy2(Path(bin_dir) / pkg.name / name / f"axis_{name}", path)
            smoke(staged)
            install(staged, destinations, args.replace)
    print("Smoke checks passed. Installed:", ", ".join(path.name for path in destinations.values()))


if __name__ == "__main__":
    main()
