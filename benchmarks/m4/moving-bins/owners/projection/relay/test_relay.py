"""Replay nnewl2 results and check that bad delivery cannot look cheaper."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from analyze import placement, read, summarize, verify

ROOT = Path(__file__).resolve().parents[6]
SOURCE = "a78db83738284e3f0d3e6e83a006541f032bf67e"
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
PREVIOUS = DATA.parent / "727c5e6a4c"


class RelayTests(unittest.TestCase):
    def test_archive(self):
        manifest = json.loads((DATA / "checks.json").read_bytes())
        self.assertEqual(manifest["source"], SOURCE)
        self.assertEqual(manifest["images"]["sha256"], hashlib.sha256((DATA / "images.json").read_bytes()).hexdigest())
        for path, digest in manifest["tools"].items():
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)
        runs = {}
        for job, phase, ranks in ((2162, "preflight", 16), (2163, "serial", 1),
                                  (2164, "measure", 4), (2165, "measure", 16)):
            path = DATA / f"{job}.json.gz"
            run = runs[job] = read(path)
            self.assertEqual((run["job"], run["source"], run["phase"]), (job, SOURCE, phase))
            self.assertEqual(run["binary"], "3a58e70757fa490feaa936d8e0f15c5eef568cb882596254f2716fadc31b7ec3")
            self.assertEqual(manifest["jobs"][str(job)]["sha256"],
                             hashlib.sha256(path.read_bytes()).hexdigest())
            results = verify(run, runs.get(2163))
            self.assertEqual(summarize(run, results), manifest["jobs"][str(job)]["summary"])
            self.assertEqual(max(v["ranks"] for v in results.values()), ranks)
        self.assertFalse(placement(runs[2164]) & placement(runs[2165]))
        self.assertEqual(runs[2164]["placement"], runs[2165]["placement"])

    def test_native(self):
        run = read(DATA / "2162.json.gz")
        prior = read(PREVIOUS / "2144.json.gz")
        images = json.loads((DATA / "images.json").read_bytes())
        self.assertEqual(images["2144"], json.loads((PREVIOUS / "images.json").read_bytes())["2144"])
        self.assertEqual(images["2144"]["source_id"], images["2162"]["source_id"])
        for key in ("prefix", "serial"):
            a, b = [v[key] for v in (prior["segments"], run["runs"])]
            for part, job in ((a, "2144"), (b, "2162")):
                self.assertEqual(part["checkpoint"], images[job][key]["file"])
            for field in ("sha256", "compared_bytes"):
                self.assertEqual(images["2144"][key][field], images["2162"][key][field])
            for left, right in zip(a["reports"], b["reports"], strict=True):
                self.assertEqual([s.rsplit(" ", 1)[0] for s in left["trace"].splitlines()],
                                 [s.rsplit(" ", 1)[0] for s in right["trace"].splitlines()])

    def test_damaged_records(self):
        original = read(DATA / "2162.json.gz")
        verify(original)
        for key in ("direct", "relay", "prefix", "restart"):
            for index in (2, 4, 5, 6, 7):
                with self.subTest(key=key, field=index):
                    trial = deepcopy(original)
                    items = trial["runs"][key]["reports"][0]["vectors"]
                    row = items[0].split()
                    row[index] = str(int(row[index])+24)
                    items[0] = " ".join(row)
                    with self.assertRaises(ValueError):
                        verify(trial)
        for field in ("screen", "vectors", "trace"):
            trial = deepcopy(original)
            row = trial["runs"]["relay"]["reports"][1]
            row[field] = row[field][1:]
            with self.assertRaises(ValueError):
                verify(trial)
        trial = deepcopy(original)
        trial["runs"]["restart"]["checkpoint"] = trial["runs"]["prefix"]["checkpoint"]
        with self.assertRaises(ValueError):
            verify(trial)

    def test_overlap(self):
        trial = read(DATA / "2162.json.gz")
        trial["placement"]["other"] = [trial["placement"]["2162"][0]]
        with self.assertRaisesRegex(ValueError, "overlap"):
            verify(trial)
        trial = read(DATA / "2162.json.gz")
        rows = trial["runs"]["relay"]["reports"]
        rows[1]["cpus"] = rows[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "CPU placement"):
            verify(trial)


if __name__ == "__main__":
    unittest.main()
