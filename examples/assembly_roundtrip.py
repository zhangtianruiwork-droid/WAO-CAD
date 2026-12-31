"""Assemble the built-in mount, bushing and shaft, then verify the STEP export.

From the repository root, run:
    python examples/assembly_roundtrip.py C:/Apps/WAO-CAD-7.0-x64.exe --out assembly-run
Python 3.11+, standard library. No provider, HTTP server or system CAD installation.
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


def mesh(path):
    """Index the binary STL vertices for the static web viewer. Units are mm."""
    stl = path.read_bytes()
    count, = struct.unpack_from("<I", stl, 80)
    if not count or len(stl) != 84 + 50 * count:
        raise ValueError("Expected a binary STL")
    vertices, triangles = {}, []
    for i in range(count):
        for offset in (96, 108, 120):
            xyz = struct.unpack_from("<3f", stl, offset + 50 * i)
            triangles.append(vertices.setdefault(xyz, len(vertices)))
    return {"points": [round(n, 6) for xyz in vertices for n in xyz], "triangles": triangles}


def build(exe, home, out):
    def call(command, **args):
        proc = subprocess.run([exe, "--call", command], env=dict(os.environ, WAO_HOME=str(home)),
                              input=json.dumps(args).encode(), capture_output=True,
                              timeout=180, check=True)
        data = json.loads(proc.stdout)
        if not data.get("ok"):
            raise RuntimeError(data.get("message", command))
        return data

    def export(files, name):
        path = Path(files[name]).resolve(strict=True)
        if not path.is_relative_to(home):
            raise ValueError("Unexpected export directory")
        return path

    source = Path(__file__).resolve().parents[1] / "web" / "showcase.js"
    demo = json.loads(source.read_text("utf8").split("export const showcase=", 1)[1])
    specs = {part["id"]: part for part in demo["parts"]}
    assembly = demo["assembly"]
    parts = []
    for item in assembly["instances"]:
        key = item["part"]
        result = call("studio_commit", **specs[key])
        item["revision"] = result["revision"]
        ref = {"id": key, "revision": item["revision"]}
        step = call("studio_verify", **ref)["step"]
        if not step["valid"]:
            raise ValueError(f"STEP readback failed for {key}")
        files = call("studio_exports", **ref)["files"]
        parts.append({**ref, "step": step, **mesh(export(files, "part.stl"))})
        print(key, item["revision"], step["faces"], "faces")

    built = call("asm_commit", **assembly)
    ref = {"id": built["id"], "revision": built["revision"]}
    step = call("asm_verify", **ref)["step"]
    report, plan = built["report"], built["plan"]
    expected = sum(part["step"]["volume_mm3"] for part in parts)
    if not (step["valid"] and step["solids"] == 3
            and math.isclose(step["volume_mm3"], expected, abs_tol=1e-5, rel_tol=0)
            and report["status"] == "clear_at_samples" and not report["collisions"]
            and len(report["frames"]) == len(plan["frames"]) == 9
            and all(row["tested"] == 3 and not row["collisions"] for row in report["frames"])):
        raise ValueError("Assembly verification failed")
    drive = plan["drive"]
    frames = []
    for i, frame in enumerate(plan["frames"]):
        degrees = drive["start"] + (drive["end"] - drive["start"]) * i / (drive["steps"] - 1)
        frames.append({"degrees": degrees, "poses": frame["matrices"], **report["frames"][i]})
    files = call("asm_exports", **ref)["files"]
    for name in ("assembly.step", "bom.csv", "motion.csv"):
        shutil.copyfile(export(files, name), out / name)
    scene = {**ref, "unit": "mm", "step": step, "parts": parts, "frames": frames}
    (out / "scene.json").write_text(json.dumps(scene, separators=(",", ":"), allow_nan=False), "utf8")
    print(f"{ref['revision']}: 3 solids, {step['volume_mm3']:.6f} mm^3, 9 sampled poses passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="New directory for STEP, CSV and mesh data")
    args = parser.parse_args()
    app = args.exe.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="wao-ax3-", ignore_cleanup_errors=True) as workspace:
        build(app, Path(workspace).resolve(), args.out)
