"""WAO rule bridge. Independently check the selected local executable against Python."""
from decimal import Decimal, ROUND_HALF_UP
import json
import math
import os
from pathlib import Path
import subprocess
import sys

_ROOT = Path(__file__).resolve().parent
_COLUMNS = ("outer", "thickness", "pcd", "count", "hole", "bore", "boss", "rise",
            "fillet", "bush", "journal", "offset", "rpm", "tol", "position", "runout")
_COMPAT = _ROOT / ("wao-check.exe" if os.name == "nt" else "wao-check")
_NATIVE = _ROOT / "wao-check-native"


def _microns(spec):
    values = []
    for key in _COLUMNS:
        x = spec[key]
        if isinstance(x, bool) or not isinstance(x, (int, float, Decimal)):
            raise ValueError(f"{key} must be numeric")
        raw = Decimal(str(x))
        if not raw.is_finite():
            raise ValueError(f"{key} must be finite")
        if key in ("count", "rpm"):
            if raw != raw.to_integral_value():
                raise ValueError(f"{key} must be an integer")
            v = raw
        else:
            v = (raw * 1000).to_integral_value(rounding=ROUND_HALF_UP)
        lower = -8000 if key == "offset" else 3 if key == "count" else 0
        if not lower <= v <= 200000:
            raise ValueError(f"{key} outside checker range")
        values.append(int(v))
    return values


def _reference(p):
    (outer, thickness, pcd, count, hole, bore, boss, _, fillet, bush, journal,
     _, _, tol, position, _) = p
    gap = bush - journal
    ratio = 0.5 if count == 6 else math.sin(math.pi / count)
    chord = pcd * ratio
    result = dict(
        outer_web_um=(outer - pcd - hole)/2 - fillet,
        inner_web_um=(pcd - hole - boss)/2,
        between_um=chord - hole,
        min_clearance_um=gap - 2*tol, max_clearance_um=gap + 2*tol,
        nominal_clearance_um=gap, collar_web_um=(boss - bore - 8000)/2,
        sleeve_wall_um=(bore - bush)/2, flat_um=thickness - 2*fillet,
    )
    checks = [("OUTER_WEB", "outer_web_um", 3000), ("INNER_WEB", "inner_web_um", 3000),
              ("HOLE_SPACING", "between_um", 3000), ("COLLAR_SEAT", "collar_web_um", 1000),
              ("FILLET_LIMIT", "flat_um", 1000), ("SLEEVE_WALL", "sleeve_wall_um", 2000)]
    result["fail"] = [code for code, field, minimum in checks if result[field] < minimum]
    warnings = []
    if gap < 0:
        warnings.append("INTERFERENCE")
    elif result["min_clearance_um"] < 0:
        warnings.append("FIT_RISK")
    elif result["min_clearance_um"] == 0:
        warnings.append("LINE_FIT")
    if result["sleeve_wall_um"] - tol < 2000:
        warnings.append("THIN_SLEEVE")
    if min(result["outer_web_um"], result["inner_web_um"]) - position/2 < 3000:
        warnings.append("POSITION_RISK")
    result["warnings"] = warnings
    result["limits"] = dict(
        max_hole_um=min(outer-pcd-2*fillet-6000-position, pcd-boss-6000-position,
                        math.floor(chord-3000)),
        max_journal_um=bush-2*tol,
        min_pcd_um=max(hole+boss+6000+position, math.ceil((hole+3000)/ratio)),
        max_pcd_um=outer-hole-2*fillet-6000-position,
    )
    return result


def _binary():
    if sys.platform == "linux" and _NATIVE.is_file():
        return _NATIVE, "rattle-native"
    if _COMPAT.is_file():
        return _COMPAT, "rustc-compat"
    return None, "python"


def evaluate(spec: dict) -> dict:
    """Return rules in micrometres. Refuse invalid or contradictory native results."""
    values = _microns(spec)
    expected = _reference(values)
    path, engine = _binary()
    if path is None:
        return {**expected, "engine": engine}
    try:
        proc = subprocess.run([str(path), *map(str, values)], capture_output=True, check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=5)
        out = json.loads(proc.stdout)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise RuntimeError(f"{engine} check failed: {exc}") from exc
    if not isinstance(out, dict) or set(out) != set(expected):
        raise RuntimeError(f"{engine} check result disagrees with Python rules")
    for field, value in expected.items():
        if field in ("fail", "warnings", "limits"):
            if out[field] != value:
                raise RuntimeError(f"{engine} result disagrees with Python: {field}")
            continue
        number = out[field]
        if type(number) not in (int, float) or not math.isclose(
                number, value, rel_tol=0.0, abs_tol=1e-8 if field == "between_um" else 0):
            raise RuntimeError(f"{engine} measurement disagrees with Python: {field}")
        # Normalise the JSON number types across platforms, preserving the binary measurement.
        out[field] = type(value)(number)
    return {**out, "engine": engine}
