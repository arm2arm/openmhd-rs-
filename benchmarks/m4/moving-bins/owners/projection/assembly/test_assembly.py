"""Audit assembly storage, communication, equality and changes of ownership."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from analyze import placement, read, summarize, verify

ROOT = Path(__file__).resolve().parents[6]
SOURCE = "741ad71e350d5fe59f52fa99e0960f61dfa55e3b"
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
PRIOR = DATA.parent / "7f757efdc6"
DRIVER = "2a80aaa6b387acafa73b03af824720f398e924f9c85d330afcf035143598d424"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AssemblyTests(unittest.TestCase):
    def test_archive(self):
        manifest = json.loads((DATA / "checks.json").read_bytes())
        self.assertEqual((manifest["source"], manifest["binaries"]["driver"]), (SOURCE, DRIVER))
        self.assertEqual(manifest["images"]["sha256"], sha(DATA / "images.json"))
        for path, digest in manifest["tools"].items():
            self.assertEqual(sha(ROOT / path), digest)
        runs = {}
        for job, phase, ranks in ((2198, "wave", 8), (2199, "gas", 8), (2200, "irregular", 4),
                                  (2201, "serial", 1), (2202, "measure", 4), (2203, "measure", 8)):
            path = DATA / f"{job}.json.gz"
            run = runs[job] = read(path)
            self.assertEqual((run["job"], run["source"], run["phase"], run["binary"]),
                             (job, SOURCE, phase, DRIVER))
            entry = manifest["jobs"][str(job)]
            self.assertEqual(entry["sha256"], sha(path))
            results = verify(run, runs.get(2201))
            rows = summarize(run, results)
            self.assertEqual(rows, entry["summary"])
            self.assertEqual(max(v["ranks"] for v in rows.values()), ranks)
            if "metric" in rows:
                baseline, local = rows["metric"], rows["assembly"]
                self.assertEqual(baseline["matrix_entries"], ranks*local["matrix_entries"])
                self.assertEqual(baseline["advance_bytes"]+local["scale_bytes"], local["advance_bytes"])
                self.assertEqual(local["scale_bytes"], 12*ranks*(ranks-1)*33)
                self.assertEqual(baseline["placement"], local["placement"])
                if run["problem"] == "wave":
                    self.assertLess(local["gas_fits"], baseline["gas_fits"])
        self.assertFalse(placement(runs[2202]) & placement(runs[2203]))
        for job, sibling in ((2202, 2203), (2203, 2202)):
            peers = {tuple(pin) for pin in runs[job]["placement"][str(sibling)]}
            self.assertEqual(peers, placement(runs[sibling]))

    def test_native(self):
        images = json.loads((DATA / "images.json").read_bytes())
        previous = json.loads((PRIOR / "images.json").read_bytes())
        self.assertEqual(len({images[str(i)]["source_id"] for i in range(2198, 2202)}), 1)
        for new, old in ((2198, 2183), (2199, 2184), (2200, 2185), (2201, 2186)):
            before = read(PRIOR / f"{old}.json.gz")["runs"]
            after = read(DATA / f"{new}.json.gz")["runs"]
            a, b = images[str(old)], images[str(new)]
            self.assertEqual(a, previous[str(old)])
            self.assertNotEqual(a["source_id"], b["source_id"])
            for key in ("serial", "prefix") if new in (2198, 2199) else ("serial",):
                self.assertEqual(before[key]["checkpoint"], a[key]["file"])
                self.assertEqual(after[key]["checkpoint"], b[key]["file"])
                for field in ("sha256", "compared_bytes"):
                    self.assertEqual(a[key][field], b[key][field])
                for left, right in zip(before[key]["reports"], after[key]["reports"], strict=True):
                    self.assertEqual([x.rsplit(" ", 1)[0] for x in left["trace"].splitlines()],
                                     [x.rsplit(" ", 1)[0] for x in right["trace"].splitlines()])

    def test_reject_dropped_coefficients(self):
        raw = read(DATA / "2198.json.gz")
        for indices, error in (((4,), "transpose mismatch"), ((5,), "transpose mismatch"),
                               ((4, 5), "incomplete distributed matrix")):
            with self.subTest(indices=indices):
                run = deepcopy(raw)
                logs = run["runs"]["assembly"]["reports"][0]["matrix"]
                fields = logs[0].split()
                for j in indices:
                    fields[j] = str(int(fields[j])-1)
                logs[0] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, error):
                    verify(run)

    def test_reject_false_fit_reduction(self):
        run = read(DATA / "2198.json.gz")
        for row in run["runs"]["assembly"]["reports"]:
            row["matrix"][0] = row["matrix"][0].rsplit(" ", 1)[0] + " 512"
        with self.assertRaisesRegex(ValueError, "no reduction in trace fits"):
            verify(run)

    def test_reject_partial_publication(self):
        run = read(DATA / "2199.json.gz")
        logs = run["runs"]["restart"]["reports"][0]["matrix"]
        fields = logs[1].split()
        fields[3] = "1"
        logs[1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "wrong matrix stage"):
            verify(run)


if __name__ == "__main__":
    unittest.main()
