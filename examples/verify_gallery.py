"""Rebuild the three synthetic gallery designs in an isolated WAO_HOME.

Usage: python examples/verify_gallery.py C:/Apps/WAO-CAD-7.0-x64.exe
Requires Python 3.11+ with only the standard library. Prints a JSON report.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
# Volume in mm³ and face count after reading each exported STEP file.
EXPECTED = {
    "split-clamp": (98497.987846, 48),
    "pulley": (184162.910872, 35),
    "heat-sink": (100857.660069, 230),
}


def check(exe, home):
    def call(operation, **parameters):
        reply = subprocess.run(
            [exe, "--call", "studio_" + operation],
            env=dict(os.environ, WAO_HOME=str(home)),
            input=json.dumps(parameters).encode(),
            capture_output=True, timeout=180, check=True,
        )
        result = json.loads(reply.stdout)
        if not result.get("ok"):
            raise RuntimeError(result.get("message", operation))
        return result

    results = {}
    for name, (volume, faces) in EXPECTED.items():
        design = json.loads((ROOT / (name + ".json")).read_bytes())
        saved = call("commit", id=name, **design)
        revision = dict(id=name, revision=saved["revision"])
        step = call("verify", **revision)["step"]
        if not (saved["report"]["valid"] and step["valid"] and step["faces"] == faces
                and math.isclose(step["volume_mm3"], volume, rel_tol=0, abs_tol=1e-5)):
            raise ValueError(f"STEP regression in {name}: {step}")
        mesh = Path(call("exports", **revision)["files"]["part.stl"]).resolve(strict=True)
        if not mesh.is_relative_to(home):
            raise ValueError("Unexpected export location")
        stl = mesh.read_bytes()
        reference = (ROOT / "gallery" / (name + ".stl")).read_bytes()
        results[name] = {
            "features": len(design["features"]),
            "volume_mm3": saved["report"]["volume_mm3"],
            "step": step,
            "stl_sha256": hashlib.sha256(stl).hexdigest(),
            # Different triangulation or ordering need not indicate a geometry error.
            "matches_gallery_bytes": stl == reference,
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    exe = parser.parse_args().exe.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="wao-gallery-", ignore_cleanup_errors=True) as work:
        print(json.dumps(check(exe, Path(work).resolve()), indent=2))
