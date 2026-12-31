"""Regression suite. No package installation, output files or network access."""
from pathlib import Path
import random
import re
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import check


def compare(spec):
    result = check.evaluate(spec)
    with patch.object(check, "_binary", return_value=(None, "python")):
        ref = check.evaluate(spec)
    assert ref.pop("engine") == "python"
    result.pop("engine")
    assert abs(ref.pop("between_um") - result.pop("between_um")) <= 1e-8
    assert result == ref


def main():
    # Do not test a stale proof body.
    def body(file):
        src = file.read_text(encoding="utf-8")
        match = re.search(r"fn rim_ok\([^)]*\) -> bool(?:\s+ensures \{[^\n]+\})?\s*(\{[^}]+\})", src)
        assert match
        return match[1]
    assert body(ROOT / "src/main.rt") == body(ROOT / "proof/src/main.rt")
    default = dict(outer=110, thickness=14, pcd=86, count=8, hole=9, bore=40, boss=54,
                   rise=12, fillet=2, bush=28, journal=27.9, offset=0, rpm=60, tol=0.02,
                   position=0.1, runout=0.05, material="steel")
    result = check.evaluate(default)
    print("Engine:", result["engine"])
    assert result["fail"] == [] and result["warnings"] == []
    assert result["limits"] == dict(max_hole_um=13900, max_journal_um=27960,
                                    min_pcd_um=69100, max_pcd_um=90900)
    assert result["outer_web_um"] == 5500 and result["inner_web_um"] == 11500
    assert result["min_clearance_um"] == 60 and result["max_clearance_um"] == 140
    cases = [
        (dict(hole=13.9), [], []),
        (dict(hole=13.901), [], ["POSITION_RISK"]),
        (dict(hole=14), [], ["POSITION_RISK"]),
        (dict(hole=14.001), ["OUTER_WEB"], ["POSITION_RISK"]),
        (dict(boss=71.001), ["INNER_WEB"], ["POSITION_RISK"]),
        (dict(count=16, hole=13.8), ["HOLE_SPACING"], []),
        (dict(boss=49.999), ["COLLAR_SEAT"], []),
        (dict(thickness=8, fillet=3.501), ["FILLET_LIMIT"], []),
        (dict(bore=31.999), ["SLEEVE_WALL"], ["THIN_SLEEVE"]),
        (dict(bore=32), [], ["THIN_SLEEVE"]),
        (dict(journal=27.96), [], ["LINE_FIT"]),
        (dict(journal=27.961), [], ["FIT_RISK"]),
        (dict(journal=28), [], ["FIT_RISK"]),
        (dict(journal=28.001), [], ["INTERFERENCE"]),
        (dict(offset=-8, rpm=3000, count=6), [], []),
    ]
    for change, errors, warnings in cases:
        spec = {**default, **change}
        result = check.evaluate(spec)
        assert result["fail"] == errors and result["warnings"] == warnings, (change,result)
        compare(spec)
    for bad in [dict(count=2), dict(count=3.5), dict(runout=float("nan")),
                dict(hole=True), dict(offset=-8.001), dict(rpm=-1)]:
        try:
            check.evaluate({**default,**bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"Accepted invalid data {bad}")

    rng = random.Random(20261220)
    ranges = {"outer":(90,180), "thickness":(8,30), "pcd":(55,165), "hole":(5,16),
              "bore":(30,65), "boss":(42,90), "rise":(6,30), "fillet":(0,5),
              "bush":(16,56), "journal":(15,56), "offset":(-8,8), "tol":(.001,.5),
              "position":(.001,1), "runout":(.001,1)}
    for i in range(140):
        sample = {k:rng.randint(round(lo*1000),round(hi*1000))/1000 for k,(lo,hi) in ranges.items()}
        compare({**sample, "count":3+i%14, "rpm":rng.randint(1,3000)})
    print(f"PASS: baseline, {len(cases)} boundary cases, 6 malformed values, 140 random comparisons.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so all assertions are enabled.")
    if len(sys.argv) == 2:
        path = Path(sys.argv[1]).resolve(strict=True)
        with patch.object(check, "_binary", return_value=(path,"rattle-native")):
            main()
    else:
        main()
