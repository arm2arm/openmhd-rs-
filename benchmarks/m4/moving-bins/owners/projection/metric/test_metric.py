"""Replay the complete measurement and reject corrupt timings, ownership and packets."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from analyze import placement, read, summarize, verify

ROOT = Path(__file__).resolve().parents[6]
SOURCE = "7f757efdc67a4dd69c0c3be04ff03f6611d244b4"
DATA = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
DRIVER = "91e10e966af964f91bc2ed4d5eee8f6886cca3f1d50238a91f613cb15f56f76f"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MetricTests(unittest.TestCase):
    def test_archive(self):
        manifest = json.loads((DATA / "checks.json").read_bytes())
        self.assertEqual(manifest["source"], SOURCE)
        self.assertEqual(manifest["binaries"]["driver"], DRIVER)
        self.assertEqual(manifest["images"]["sha256"], sha(DATA / "images.json"))
        for path, digest in manifest["tools"].items():
            self.assertEqual(sha(ROOT / path), digest)
        runs = {}
        for job, phase, ranks in ((2183, "wave", 8), (2184, "gas", 8), (2185, "irregular", 4),
                                  (2186, "serial", 1), (2187, "measure", 4), (2188, "measure", 8)):
            path = DATA / f"{job}.json.gz"
            run = runs[job] = read(path)
            self.assertEqual((run["job"], run["source"], run["phase"], run["binary"]),
                             (job, SOURCE, phase, DRIVER))
            entry = manifest["jobs"][str(job)]
            self.assertEqual(entry["sha256"], sha(path))
            results = verify(run, runs.get(2186))
            self.assertEqual(summarize(run, results), entry["summary"])
            self.assertEqual(max(v["ranks"] for v in results.values()), ranks)
            for name, result in results.items():
                if name in ("serial", "restart", "prefix"):
                    continue
                copies = 1 if run["runs"][name]["policy"].startswith("metric") else ranks
                self.assertEqual(result["intermediate_rows"], 12*run["side"]**3*copies)
        self.assertFalse(placement(runs[2187]) & placement(runs[2188]))
        for job, sibling in ((2187, 2188), (2188, 2187)):
            peers = {tuple(pin) for pin in runs[job]["placement"][str(sibling)]}
            self.assertEqual(peers, placement(runs[sibling]))

    def test_native(self):
        images = json.loads((DATA / "images.json").read_bytes())
        for new, old in ((2183, 2162), (2184, 2145), (2185, 2143), (2186, 2163)):
            parent = DATA.parent / ("727c5e6a4c" if old < 2162 else "a78db83738")
            previous = read(parent / f"{old}.json.gz")
            before = previous["segments" if old < 2162 else "runs"]
            after = read(DATA / f"{new}.json.gz")["runs"]
            a, b = images[str(old)], images[str(new)]
            self.assertEqual(a["source_id"], "66925635ec91177275436e84a2c84e3209cf183738338327439b8f171e029bb0")
            self.assertEqual(b["source_id"], "64f54ad6a7197a0b86a66faab1ea0b7aba68cde97f0277f757dee8e8eaee1376")
            prior = json.loads((parent / "images.json").read_bytes()).get(str(old))
            for key in ("serial", "prefix") if new in (2183, 2184) else ("serial",):
                if prior:
                    self.assertEqual(prior[key], a[key])
                self.assertEqual(before[key]["checkpoint"], a[key]["file"])
                self.assertEqual(after[key]["checkpoint"], b[key]["file"])
                for field in ("sha256", "compared_bytes"):
                    self.assertEqual(a[key][field], b[key][field])
                for left, right in zip(before[key]["reports"], after[key]["reports"], strict=True):
                    # Only the last column depends on the executable digest.
                    self.assertEqual([x.rsplit(" ", 1)[0] for x in left["trace"].splitlines()],
                                     [x.rsplit(" ", 1)[0] for x in right["trace"].splitlines()])

    def test_reject_bad_profiles(self):
        raw = read(DATA / "2183.json.gz")
        for group, field, invalid, reason in (
                ("phase", 3, "1", "team"),
                ("phase", 5, "512", "operator ownership"),
                ("phase", 6, "512", "operator ownership"),
                ("phase", 8, "nan", "phase duration"),
                ("phase", 8, "900.000000000", "phase budget"),
                ("field", 6, "0", "field recipients"),
                ("field", 2, "2", "field recipients")):
            with self.subTest(group=group, field=field, invalid=invalid):
                run = deepcopy(raw)
                lines = run["runs"]["metric"]["reports"][0][group]
                tokens = lines[0].split()
                tokens[field] = invalid
                lines[0] = " ".join(tokens)
                with self.assertRaisesRegex(ValueError, reason):
                    verify(run)

    def test_reject_dropped_repartition(self):
        run = read(DATA / "2183.json.gz")
        for row in run["runs"]["metric"]["reports"]:
            for i, line in enumerate(row["stats"]):
                fields = line.split()
                if fields[0] == "PLAN" and fields[2] == "2":
                    fields[-1] = "0"
                    row["stats"][i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "cut decision"):
            verify(run)

    def test_reject_worker_overlap(self):
        run = read(DATA / "2184.json.gz")
        rows = run["runs"]["team"]["reports"]
        rows[1]["cpus"][-1] = rows[0]["cpus"][-1]
        rows[1]["node"] = rows[0]["node"]
        with self.assertRaisesRegex(ValueError, "CPU placement"):
            verify(run)

    def test_reject_incomplete_restart(self):
        run = read(DATA / "2183.json.gz")
        run["runs"]["restart"]["reports"][0]["field"].pop()
        with self.assertRaises(ValueError):
            verify(run)


if __name__ == "__main__":
    unittest.main()
