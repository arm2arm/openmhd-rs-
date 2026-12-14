"""Verify the frozen two-node experiment and reject damaged evidence."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from replay import INDEX, SOURCE, indexed, read, sha, verify

ROOT = Path(__file__).resolve().parents[5]
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seal = json.loads((DATA/"checks.json").read_bytes())
        cls.index = json.loads((DATA/"indexed.json").read_bytes())
        cls.runs = {name: read(DATA/f"{desc['job']}.json.gz") for name, desc in cls.seal["runs"].items()}

    def test_comparisons(self):
        self.assertEqual(self.seal["source"], SOURCE)
        self.assertEqual(self.seal["indexed"]["sha256"], sha(DATA/"indexed.json"))
        for path, digest in self.seal["tools"].items():
            self.assertEqual(sha(ROOT/path), digest)
        for name, record in self.runs.items():
            entry = self.seal["runs"][name]
            self.assertEqual(record["binary"], self.seal["binaries"]["driver"])
            self.assertEqual(record["job"], entry["job"])
            self.assertEqual(entry["sha256"], sha(DATA/f"{entry['job']}.json.gz"))
        self.assertEqual(self.seal["results"], verify(self.runs))
        self.assertEqual(self.index["source"], INDEX)
        self.assertEqual(self.seal["indexed"]["comparison"], indexed(self.index))

    def test_merged_forecasts(self):
        path = DATA / "integration.json"
        self.assertEqual(sha(path), "2f16e1c470b7e5bf687665f1c892ef9850ac53f26df25395230e93004f780839")
        report = json.loads(path.read_bytes())
        self.assertEqual(report["workspace"]["source"], report["source"])
        wave = report["wave"]
        self.assertEqual(set(wave["checkpoint"]), {"serial", "assembly", "clip", "work"})
        self.assertEqual(len(set(wave["checkpoint"].values())), 1)
        plans = wave["rank_zero_plans"]
        self.assertEqual(plans["assembly"], plans["clip"])
        self.assertEqual([r[-1] for r in plans["clip"]], [0, 0, 320, 0])
        self.assertEqual([r[-1] for r in plans["work"]], [0]*4)
        for rows in plans.values():
            self.assertEqual([r[0] for r in rows], list(range(4)))
            for _, total, local, peak, old, trial, proposed, busiest, moved in rows:
                self.assertLessEqual(local, peak)
                self.assertEqual(old*4*100 > total*115, bool(trial))
                self.assertEqual(moved, proposed if 0 < trial < old else 0)
                self.assertLessEqual(busiest, proposed)

    def test_against_previous_build(self):
        path = DATA / "images.json"
        self.assertEqual(self.seal["images"]["sha256"], sha(path))
        current = json.loads(path.read_bytes())
        prior = json.loads((DATA.parent / "741ad71e35/images.json").read_bytes())
        sources = set()
        for phase, job in (("wave", "2198"), ("gas", "2199"), ("serial", "2200")):
            before = current[job]
            self.assertEqual(before["source_id"], prior[job]["source_id"])
            self.assertEqual(before["serial"], prior[job]["serial"])
            run = self.runs[phase]
            after = current[str(run["job"])]
            sources.add(after["source_id"])
            self.assertEqual(after["serial"]["file"], run["runs"]["serial"]["checkpoint"])
            for field in ("sha256", "compared_bytes"):
                self.assertEqual(after["serial"][field], before["serial"][field])
        self.assertEqual(len(sources), 1)

    def test_native_and_fault_controls(self):
        native = self.seal["native"]
        self.assertEqual(native["job"], 2280)
        self.assertEqual((native["endpoint_bytes"], native["pending_bytes"]), (11342, 180726))
        for name in ("serial", "assembly", "clip", "restart", "prefix"):
            part = self.runs[name]["runs"][name]
            self.assertEqual(part["checkpoint"], native["pending" if name == "prefix" else "endpoint"])
        for job, route in (("2268", "direct"), ("2269", "relay")):
            rows = [f"CLIPPED {rank} damaged recipient retry" for rank in range(4)]
            self.assertEqual(self.seal["controls"][job], [route, *rows, f"COMPLETE {job}"])
        full = self.seal["results"]
        for name in ("gas", "wave"):
            changes = [r[3] for r in full[name]["clip"]["cuts"]]
            self.assertEqual(changes, [0, 0, 320, 0] if name == "wave" else [0]*4)
        self.assertEqual(full["clip"]["clip"]["cuts"], [[0, 0, 24, 0]] + [[24, 0, 24, 0]]*3)

    def test_reject_incomplete_tiling_or_wrong_geometry(self):
        for j in (2, 4, 5, 6, 9, 10, 13):
            with self.subTest(field=j):
                index = deepcopy(self.index)
                report = index["mpi"]["rows"][1]
                row = report["line"].split()
                row[j] = "0"*64 if j == 13 else str(int(row[j])+1)
                report["line"] = " ".join(row)
                with self.assertRaises(ValueError):
                    indexed(index)

    def test_reject_missing_clipping_task(self):
        runs = deepcopy(self.runs)
        lines = runs["clip"]["runs"]["clip"]["reports"][0]["clip"]
        row = lines[0].split()
        row[3] = str(int(row[3])-1)
        lines[0] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "clip task"):
            verify(runs)

    def test_reject_spurious_product_clip(self):
        runs = deepcopy(self.runs)
        lines = runs["wave"]["runs"]["clip"]["reports"][0]["clip"]
        row = lines[0].split()
        row[4] = "512"
        lines[0] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "spurious clipping"):
            verify(runs)

    def test_reject_lost_packet_bytes(self):
        runs = deepcopy(self.runs)
        for report in runs["clip"]["runs"]["clip"]["reports"]:
            fields = report["clip"][1].split()
            fields[7] = str(int(fields[7])-1)
            report["clip"][1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "unexplained advance bytes"):
            verify(runs)

    def test_reject_changed_pending_trajectory(self):
        runs = deepcopy(self.runs)
        report = runs["restart"]["runs"]["restart"]["reports"][2]
        lines = report["trace"].splitlines()
        tick = lines[1].split()
        tick[-1] = "0"*64
        lines[1] = " ".join(tick)
        report["trace"] = "\n".join(lines)
        with self.assertRaisesRegex(ValueError, "serial divergence"):
            verify(runs)


if __name__ == "__main__":
    unittest.main()
