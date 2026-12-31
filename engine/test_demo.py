"""End-to-end WAO regression, including the actual geometry and .rt workers.

Run python test_demo.py from an unpacked installation. The test ignores the
operator's WAO_DATA and never opens the user's project database.
"""
import csv
import importlib.util
import json
import math
import os
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch


APP = Path(__file__).resolve().parent


class DemoWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="axis-regression-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, {"WAO_DATA": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        # Load a separate module even if an importing application already
        # opened its own domain module and bound that module to a real DB.
        spec = importlib.util.spec_from_file_location("axis_test_domain", APP/"domain.py")
        self.domain = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.domain)
        self.assertEqual(self.domain.DB, self.root)

    def request(self, command, *, error=None, **data):
        result = self.domain.dispatch(command, {"actor":"regression", **data})
        self.assertEqual(result["ok"], error is None, result)
        if error:
            self.assertEqual(result["code"], error, result)
        return result

    def check_package(self, model):
        rev, p, report = model["revision"], model["spec"], model["report"]
        base = self.root/rev
        files = self.request("exports", revision=rev)["files"]
        for name in ("assembly.step","flange.step","sleeve.step","shaft.step",
                     "drawing.svg","flange.dxf","bom.csv","motion.csv","report.json",
                     "spec.json","plan.json","record.json","project.zip"):
            self.assertEqual(Path(files[name]).resolve(), base/name)
            self.assertGreater((base/name).stat().st_size, 0)
        with zipfile.ZipFile(base/"project.zip") as archive:
            self.assertIsNone(archive.testzip())
            for name in files:
                if name != "project.zip":
                    self.assertEqual(archive.read(name), (base/name).read_bytes(), name)
        self.assertEqual(json.loads((base/"spec.json").read_bytes()), p)
        self.assertEqual(json.loads((base/"report.json").read_bytes()), report)
        self.assertEqual(json.loads((base/"record.json").read_bytes())["revision"], rev)
        drawing = ET.parse(base/"drawing.svg").getroot()
        self.assertTrue(drawing.tag.endswith("svg"))
        labels = "".join(drawing.itertext())
        self.assertIn(rev, labels)
        self.assertIn(self.domain.MATERIALS[p["material"]], labels)
        dxf = (base/"flange.dxf").read_text(encoding="ascii").splitlines()
        self.assertEqual(dxf.count("CIRCLE"), p["count"]+2)
        self.assertEqual(dxf[-1], "EOF")
        with (base/"bom.csv").open(encoding="utf-8-sig",newline="") as stream:
            bom = list(csv.reader(stream))[1:]
        self.assertEqual(len(bom), 3)
        self.assertEqual(bom[0][2], self.domain.MATERIALS[p["material"]])
        self.assertAlmostEqual(sum(float(row[-1]) for row in bom), model["mass_g"], delta=0.0002)
        with (base/"motion.csv").open(encoding="utf-8-sig",newline="") as stream:
            samples = list(csv.reader(stream))[1:]
        self.assertGreaterEqual(len(samples), 3)
        self.assertEqual(float(samples[0][1]), 0)
        self.assertEqual(float(samples[-1][1]), 360)
        self.assertAlmostEqual(float(samples[-1][0]), 60/p["rpm"])
        for _,_,x,y,z in samples:
            self.assertAlmostEqual(math.hypot(float(x), float(y)), p["journal"]/2)
            self.assertAlmostEqual(float(z), p["thickness"]+p["rise"]+19+p["offset"])
        self.assertEqual(report["plan_source"], "plan.json")
        self.assertEqual(set(report["parts"]), {"flange","shaft","sleeve"})
        mesh = json.loads((base/"mesh.json").read_bytes())
        for key, info in report["parts"].items():
            self.assertTrue(info["valid"])
            self.assertGreater(info["volume_mm3"], 0)
            self.assertLess(info["volume_error_mm3"], info["volume_mm3"]*5e-6)
            self.assertGreater(len(mesh[key]["positions"]), 0)
            self.assertEqual(len(mesh[key]["positions"])%9, 0)
            self.assertEqual(len(mesh[key]["positions"]), len(mesh[key]["normals"]))
        # Reopen the four actual STEP files in a new process.
        step = self.request("verify", revision=rev)["step"]
        self.assertTrue(step["valid"])
        self.assertEqual((step["solids"],step["checked_files"]), (3,4))
        dims = step["measurements"]
        self.assertEqual(dims["count"], p["count"])
        self.assertLess(dims["max_hole_error_mm"], 1e-5)
        for key in ("outer","bore","thickness","rise","pcd","hole","fillet","bush","journal"):
            self.assertAlmostEqual(dims[key+"_mm"], p[key], delta=1e-5)
        self.assertAlmostEqual(dims["shaft_ends_z_mm"][0], p["offset"]-16, delta=1e-5)

    def test_full_workflow(self):
        initial = self.request("initialize")
        a = initial["revision"]
        self.assertEqual(initial["status"], "passed")
        self.assertEqual(self.request("initialize")["revision"], a)
        self.check_package(initial)
        original = (self.root/a/"project.zip").read_bytes()

        # Change multiple linked features, material, and kinematics in one commit.
        edits = dict(count=7, fillet=0, thickness=18, material="aluminum", rpm=120, offset=1.5)
        preview = self.request("preview", base=a, changes=edits)
        self.assertFalse(preview["saved"])
        self.assertEqual(self.request("inspect")["revision"], a)
        edited = self.request("commit", base=a, changes=edits, note="Odd holes / no radius")
        b = edited["revision"]
        self.assertEqual(edited["spec"], {**initial["spec"], **edits})
        self.assertEqual(edited["base"], a)
        self.assertEqual(edited["plan"]["density"][0],2700)
        self.assertEqual(edited["report"]["measurements"]["count"],7)
        self.check_package(edited)
        # Substitute a valid but different assembly in this isolated test DB.
        # The shape checks must reject it, even though it has three solids.
        candidate = self.root/b/"assembly.step"
        correct = candidate.read_bytes()
        try:
            candidate.write_bytes((self.root/a/"assembly.step").read_bytes())
            failed = self.domain.dispatch("verify", {"revision":b})
            self.assertFalse(failed["ok"],failed)
        finally:
            candidate.write_bytes(correct)
        self.assertTrue(self.request("verify",revision=b)["step"]["valid"])

        # Reject a nominal outer web of only 1 mm before publishing a revision.
        bad = self.request("commit",base=b,changes={"pcd":99},error="DESIGN_RULE")
        self.assertIn("OUTER_WEB", bad["checks"]["fail"])
        self.assertEqual(bad["checks"]["outer_web_um"],1000)
        self.assertEqual(self.request("inspect")["revision"], b)
        self.assertEqual(len(self.request("history")["versions"]),2)
        self.assertEqual({x.name for x in self.root.iterdir() if x.is_dir()}, {a,b})

        # This intentionally valid pair of parts overlaps. Compare the exact
        # B-Rep intersection against a separately calculated cylindrical shell.
        tight = self.request("commit",base=b,changes={"journal":28.25})
        c, p = tight["revision"], tight["spec"]
        self.assertEqual(tight["status"],"interference")
        self.assertIn("INTERFERENCE",tight["report"]["checks"]["warnings"])
        overlaps = tight["report"]["interferences"]
        self.assertEqual(len(overlaps),3)
        clash = [v for v in overlaps if v["volume_mm3"]>1e-5]
        self.assertEqual(len(clash),1)
        self.assertEqual({clash[0]["a"],clash[0]["b"]},{"sleeve","shaft"})
        overlap = math.pi/4*(p["journal"]**2-p["bush"]**2)*(p["thickness"]+p["rise"]+3)
        self.assertAlmostEqual(clash[0]["volume_mm3"],overlap,delta=1e-5)
        self.assertEqual(self.request("verify",revision=c)["model_status"],"interference")

        restored = self.request("restore",base=c,revision=a)
        d = restored["revision"]
        self.assertNotIn(d,(a,b,c))
        self.assertEqual((restored["source"],restored["base"]), (a,c))
        self.assertEqual(restored["spec"],initial["spec"])
        self.assertEqual(restored["status"],"passed")
        self.assertEqual(self.request("inspect",revision=c)["status"],"interference")
        self.assertEqual((self.root/a/"project.zip").read_bytes(),original)

        # Two writers submit the same baseline concurrently. Exactly one wins.
        ready = threading.Barrier(2,timeout=15)
        def writer(n):
            ready.wait()
            return self.domain.dispatch("commit",dict(base=d,changes={"count":n},actor=f"client-{n}"))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(writer,[6,10]))
        self.assertEqual(sum(x["ok"] for x in results),1,results)
        winner, loser = sorted(results,key=lambda x:not x["ok"])
        self.assertEqual(loser["code"],"REVISION_CONFLICT")
        self.assertEqual(loser["latest"],winner["revision"])
        latest = self.request("inspect")
        self.assertEqual(latest["revision"],winner["revision"])
        self.assertEqual(latest["base"],d)
        self.assertEqual(len(self.request("history")["versions"]),5)

        values=dict(revision=d,dx=0.03,dy=-0.04,reading_min=0.02,reading_max=0.07)
        met = self.request("measure",**values)["measurement"]
        self.assertTrue(met["ok"])
        self.assertEqual((met["actual_position"],met["actual_runout"]),(0.1,0.05))
        met = self.request("measure",**{**values,"dx":0.031,"reading_max":0.071})["measurement"]
        self.assertFalse(met["ok"] or met["position_ok"] or met["runout_ok"])
        self.request("measure",**{**values,"reading_max":0.01},error="INVALID_INPUT")
        events = self.request("audit")["events"]
        for error in ("DESIGN_RULE","REVISION_CONFLICT","INVALID_INPUT"):
            self.assertTrue(any(e["data"].get("code")==error for e in events),error)
        self.assertTrue(any(e["name"]=="measure" and (e["data"].get("measurement") or {}).get("ok")
                            for e in events))
        self.assertEqual(self.request("inspect")["revision"],winner["revision"])


if __name__=="__main__":
    unittest.main(verbosity=2)
