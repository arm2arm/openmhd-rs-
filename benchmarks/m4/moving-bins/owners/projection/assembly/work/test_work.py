"""Audit cell work, decision thresholds, MPI costs and native restarts."""
import hashlib
import json
from pathlib import Path
import unittest

from replay import DRIVER, SOURCE, placement, read, summarize, verify

ROOT = Path(__file__).resolve().parents[7]
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
PRIOR = DATA.parent / "741ad71e35"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ForecastTests(unittest.TestCase):
    def test_archive(self):
        manifest = json.loads((DATA / "checks.json").read_bytes())
        self.assertEqual((manifest["source"], manifest["binaries"]["driver"]), (SOURCE, DRIVER))
        self.assertEqual(manifest["images"]["sha256"], sha(DATA / "images.json"))
        for path, digest in manifest["tools"].items():
            self.assertEqual(sha(ROOT / path), digest)
        runs = {}
        for job, phase, ranks in ((2258, "wave", 8), (2259, "gas", 8),
                                  (2260, "serial", 1), (2261, "measure", 4), (2262, "measure", 8)):
            path = DATA / f"{job}.json.gz"
            run = runs[job] = read(path)
            self.assertEqual((run["job"], run["source"], run["phase"], run["binary"]),
                             (job, SOURCE, phase, DRIVER))
            entry = manifest["jobs"][str(job)]
            self.assertEqual(entry["sha256"], sha(path))
            results = verify(run, runs.get(2260))
            rows = summarize(run, results)
            self.assertEqual(rows, entry["summary"])
            self.assertEqual(max(v["ranks"] for v in rows.values()), ranks)
            if "work" in rows:
                baseline, work = rows["assembly"], rows["work"]
                switches = [i for i, d in enumerate(baseline["placement"], 1) if d["changed"]]
                self.assertEqual(switches, [3] if run["problem"] == "wave" else [])
                self.assertFalse(any(d["changed"] for d in work["placement"]))
                for a, w in zip(baseline["windows"], work["windows"], strict=True):
                    self.assertEqual(a["commit_ratio"], 1)
                    self.assertEqual(a["entry_ratio"], 1.5)
                    self.assertLess(w["entry_ratio"], a["entry_ratio"])
                    self.assertLess(w["work_ratio"], a["work_ratio"])
                    self.assertGreater(w["commit_ratio"], a["commit_ratio"])
        self.assertFalse(placement(runs[2261]) & placement(runs[2262]))
        for job, sibling in ((2261, 2262), (2262, 2261)):
            peers = {tuple(pin) for pin in runs[job]["placement"][str(sibling)]}
            self.assertEqual(peers, placement(runs[sibling]))

    def test_native(self):
        images = json.loads((DATA / "images.json").read_bytes())
        previous = json.loads((PRIOR / "images.json").read_bytes())
        self.assertEqual(len({images[str(i)]["source_id"] for i in (2258, 2259, 2260)}), 1)
        for new, old in ((2258, 2198), (2259, 2199), (2260, 2201)):
            before = read(PRIOR / f"{old}.json.gz")["runs"]
            after = read(DATA / f"{new}.json.gz")["runs"]
            a, b = images[str(old)], images[str(new)]
            self.assertEqual(a, previous[str(old)])
            self.assertNotEqual(a["source_id"], b["source_id"])
            for key in ("serial", "prefix") if new in (2258, 2259) else ("serial",):
                self.assertEqual(before[key]["checkpoint"], a[key]["file"])
                self.assertEqual(after[key]["checkpoint"], b[key]["file"])
                for field in ("sha256", "compared_bytes"):
                    self.assertEqual(a[key][field], b[key][field])
                for left, right in zip(before[key]["reports"], after[key]["reports"], strict=True):
                    self.assertEqual([x.split()[8:-1] for x in left["trace"].splitlines()],
                                     [x.split()[8:-1] for x in right["trace"].splitlines()])

    def test_exact_threshold(self):
        run = read(DATA / "2258.json.gz")
        work = verify(run)["work"]
        self.assertEqual(work["cuts"][2], [552, 0, 552, 0])
        self.assertEqual(work["windows"][2]["work_ratio"], 1.15)
        for row in run["runs"]["work"]["reports"]:
            lines = row["stats"]
            i = next(i for i, v in enumerate(lines) if v.startswith("PLAN ") and v.split()[2] == "2")
            fields = lines[i].split()
            fields[7] = "483"
            lines[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "15 percent trigger"):
            verify(run)

    def test_reject_changed_rows(self):
        run = read(DATA / "2259.json.gz")
        log = run["runs"]["work"]["reports"][0]["phase"]
        fields = log[0].split()
        fields[6] = str(int(fields[6])-1)
        log[0] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "magnetic prediction rows"):
            verify(run)

    def test_reject_changed_local_forecast(self):
        run = read(DATA / "2258.json.gz")
        log = run["runs"]["work"]["reports"][0]["stats"]
        i = next(i for i, v in enumerate(log) if v.startswith("PLAN "))
        fields = log[i].split()
        fields[4] = str(int(fields[4])+1)
        log[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "commit forecast"):
            verify(run)

    def test_reject_stale_restart_forecast(self):
        run = read(DATA / "2258.json.gz")
        for r, change in [(0, 1), (1, -1)]:
            log = run["runs"]["restart"]["reports"][r]["stats"]
            i = next(i for i, v in enumerate(log) if v.startswith("PLAN "))
            fields = log[i].split()
            fields[4] = str(int(fields[4])+change)
            log[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "restart forecast"):
            verify(run)


if __name__ == "__main__":
    unittest.main()
