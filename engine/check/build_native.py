"""Experimental Linux-only Bazel builds against an already bootstrapped Rattle source tree."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="inner rattle directory with bazel/rules.bzl")
    parser.add_argument("--contract", action="store_true", help="build and run only the rim contract")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != "x86_64":
        parser.error("The upstream compiler requires x86-64 Linux.")
    root = args.workspace.resolve()
    if not (root / "bazel/rules.bzl").is_file() or not (root / "library/std").is_dir():
        parser.error("Select the inner Rattle Bazel workspace.")
    if not shutil.which("bazel"):
        parser.error("Bazelisk must be available as bazel.")
    source = HERE / "proof" if args.contract else HERE
    name = "axis_rim" if args.contract else "wao_check"
    # A new package per build avoids overwriting any file in the upstream checkout.
    with tempfile.TemporaryDirectory(prefix="axis_probe_", dir=root) as tmp:
        pkg = Path(tmp)
        shutil.copyfile(source / "BUILD.bazel", pkg / "BUILD.bazel")
        shutil.copytree(source / "src", pkg / "src")
        if args.contract:
            shutil.copytree(source / "proofs", pkg / "proofs")
        label = f"//{pkg.name}:{name}"
        subprocess.run(["bazel", "build", label], cwd=root, check=True)
        bazel_bin = subprocess.check_output(["bazel", "info", "bazel-bin"], cwd=root, text=True).strip()
        exe = Path(bazel_bin) / pkg.name / name
        if args.contract:
            subprocess.run([str(exe)], cwd=root, check=True)
            print("Rim contract target returned zero. Inspect the Bazel proof and axiom logs.")
            return
        # Only promote the candidate after comparing it against Python on this host.
        with tempfile.TemporaryDirectory(dir=HERE) as staging:
            binary = Path(staging) / "wao-check-native"
            shutil.copy2(exe, binary)
            subprocess.run([sys.executable, "-B", str(HERE / "test_rules.py"), str(binary)],
                           cwd=HERE, check=True)
            os.replace(binary, HERE / "wao-check-native")
    print("Installed wao-check-native. This is not a proof of the whole CAD design.")


if __name__ == "__main__":
    main()
