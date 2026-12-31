"""Run two versioned edits in a new WAO_HOME. Python 3.11+, standard library only.
Usage: python examples/pulley_roundtrip.py C:/Apps/WAO-CAD-7.0-x64.exe
Use --out DIRECTORY to keep both verified STEP exports in a NEW directory.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("exe", type=Path)
parser.add_argument("--out", type=Path)
args = parser.parse_args()
exe = args.exe.resolve(strict=True)


def call(op, **params):
    p = subprocess.run([exe, "--call", "studio_" + op],
                       env=env, input=json.dumps(params).encode("utf-8"),
                       capture_output=True, check=True, timeout=180)
    result = json.loads(p.stdout)
    if not result.get("ok"):
        raise RuntimeError(result.get("message", str(result)))
    return result


source = Path(__file__).with_name("pulley.json")
spec = json.loads(source.read_bytes())
volumes = []
if args.out:
    args.out.mkdir(parents=True, exist_ok=False)
with tempfile.TemporaryDirectory(prefix="wao-pulley-", ignore_cleanup_errors=True) as directory:
    env = dict(os.environ, WAO_HOME=directory)
    spec["id"] = "pulley"
    for count in (6, 8):
        cut = spec["features"][1]
        cut["pattern"]["count"] = count
        cut["name"] = f"Web cut × {count}"
        preview = call("preview", **spec)
        if preview["saved"] or not preview["report"]["valid"]:
            raise RuntimeError("Invalid preview")
        saved = call("commit", **spec, note=f"{count} web holes")
        rev = saved["revision"]
        verified = call("verify", id="pulley", revision=rev)
        if not verified["step"]["valid"]:
            raise RuntimeError("STEP verification failed")
        volume = preview["report"]["volume_mm3"]
        volumes.append(volume)
        print(f"{rev} | {count} holes | {volume:,.6f} mm^3 | STEP valid")
        if args.out:
            path = Path(call("exports", id="pulley", revision=rev)["files"]["part.step"]).resolve()
            if not path.is_relative_to(Path(directory).resolve()):
                raise RuntimeError("Unexpected project location")
            shutil.copyfile(path, args.out / f"pulley-{rev}.step")
        spec["base"] = rev
    difference = volumes[0] - volumes[1]
    # Ø17 mm circles cut through the 14 mm web at r=42 mm.
    expected = 2 * math.pi * (17 / 2)**2 * (18 - 4)
    if not math.isclose(difference, expected, rel_tol=1e-7, abs_tol=1e-5):
        raise RuntimeError(f"Volume check failed: {difference} vs {expected}")
    if len(call("inspect", id="pulley")["history"]) != 2:
        raise RuntimeError("Expected two editable revisions")
    print(f"Removed {difference:,.6f} mm^3 | analytic check passed")
