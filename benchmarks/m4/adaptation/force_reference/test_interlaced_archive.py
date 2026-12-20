"""Replay the numerical and rank controls without NumPy, MPI or Slurm."""
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

from interlaced_results import census, inspect, owners, tables, timings
from package_interlaced import case, digest
from test_band_archive import ARCHIVE, DIGEST, read
from test_probe_archive import BASE, SHA, payload
from live_checkpoint import inspect_state
from verify_density import history

SOURCE = BASE / "169c7f6bf7/interlaced.zip"
PIN = "f52d5a1db221b5a1c4dea1f7df335833b0dd131a159a7e2f6aa38cc27d9cef77"
EXE = "3a8fa6421f8e785f62682a603cd7e62a02e32a5dc875190d57288ffd006feb11"


def open_records(source, pin):
    if digest(source.read_bytes()) != pin:
        raise ValueError("unrecognized interlaced archive")
    with ZipFile(source) as z:
        if len(set(z.namelist())) != len(z.namelist()) or len(z.namelist()) != 34:
            raise ValueError("archive inventory")
        return {key: z.read(key) for key in z.namelist()}


def reduce(data):
    runs = json.loads(data["runs.json"])
    audits = json.loads(data["audit.json"])
    results = [inspect(runs, audits, i, data, EXE) for i in range(8)]
    measurements = {t: timings(data[f"time-{t}.txt"], t) for t in (1, 4)}
    rank = owners(data, runs, results[0]["history"]["blocks"])
    return results, measurements, rank


class InterlacedArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = open_records(SOURCE, PIN)
        cls.runs = json.loads(cls.data["runs.json"])
        cls.audits = json.loads(cls.data["audit.json"])
        cls.results, cls.measurements, cls.rank = reduce(cls.data)

    def test_records_and_layouts(self):
        self.assertEqual(len(self.runs), 29)
        self.assertEqual(len({r["job"] for r in self.runs.values()}), 29)
        self.assertEqual(len(self.audits), 8*17)
        self.assertEqual(len(self.rank["windows"]), 64)
        self.assertTrue(all(v > 0 for v in self.rank["commits"]))
        self.assertGreater(sum(w["sent_pending"] for w in self.rank["windows"]), 0)
        first = self.results[0]["history"]["blocks"]
        for result in self.results:
            blocks = result["history"]["blocks"]
            for a, b in zip(first, blocks, strict=True):
                for key in ("action", "target", "site", "cells"):
                    self.assertEqual(a[key], b[key])

    def test_measured_errors_and_unresolved_divergence(self):
        for result in self.results:
            h = result["history"]
            self.assertEqual(h["counts"], {"Merge": 3, "Split": 11, "Keep": 2})
            self.assertEqual(result["state"]["cells"], 72)
            self.assertTrue(all(n > 0 for n in h["exceedances"].values()))
        for i in (0, 2, 4, 6):
            pair, single = self.results[i:i+2]
            for a, b in zip(pair["frames"], single["frames"], strict=True):
                for key in ("gas", "dm", "binding"):
                    self.assertLess(a["transport"][key], b["transport"][key])
        for i in range(4):
            mixed, fine = self.results[i], self.results[i+4]
            self.assertNotEqual(mixed["history"]["blocks"], fine["history"]["blocks"])

    def test_reject_wrong_sampling_cutoff_clock_and_corruption(self):
        data = self.data
        trace = data["full-0.txt"]
        checkpoint = data["full-0.restart"]
        for i in (1, 2, 4):
            with self.assertRaises(ValueError):
                census(trace, checkpoint, *case(i), False, EXE)
        with self.assertRaisesRegex(ValueError, "checksum"):
            census(trace, checkpoint[:-1]+bytes([checkpoint[-1] ^ 1]), *case(0), False, EXE)
        with self.assertRaisesRegex(ValueError, "executable"):
            census(trace, checkpoint, *case(0), False, "0"*64)

    def test_require_the_exact_reported_conservation_diagnostic(self):
        audits = json.loads(self.data["audit.json"])
        audits[0]["state"]["joint_defect"] = 0.0
        with self.assertRaisesRegex(ValueError, "derived checkpoint state"):
            inspect(self.runs, audits, 0, self.data, EXE)

    def test_legacy_serial_and_explicit_team(self):
        old = read(BASE / "76b497b565/forces.zip", SHA)
        band = read(ARCHIVE, DIGEST)
        for i, key in enumerate(("4-one", "8-one", "16-one", "8-end")):
            serial, team = [self.runs[f"legacy-{i}-{t}"] for t in (1, 4)]
            self.assertEqual((serial["threads"], team["threads"]), (1, 4))
            current = self.data[f"legacy-{i}.restart"]
            for r in (serial, team):
                self.assertEqual(r["ranks"], 1)
                self.assertEqual(r["trace"], serial["trace"])
                self.assertEqual(r["ordinary"], digest(old[key+".txt"]))
                self.assertEqual(r["bands"], digest(band[key+".txt"]))
                self.assertEqual(r["restart"], digest(current))
            lines = [s for s in old[key+".txt"].decode().splitlines() if s.startswith("DENSITY ")]
            blocks = history(lines, pilot=key.endswith("-one"))["blocks"]
            inspect_state(current, int(key.split("-")[0]), True, False, blocks, EXE)
            self.assertEqual(payload(current), payload(band[key+".restart"]))

    def test_both_tables(self):
        report = Path(__file__).with_name("INTERLACE.md").read_text()
        self.assertIn(tables(self.results, self.measurements), report)


if __name__ == "__main__":
    if sys.argv[1:] == ["--tables"]:
        studies, costs, layout = reduce(open_records(SOURCE, PIN))
        print(tables(studies, costs))
        print("Pending transfers", sum(w["sent_pending"] for w in layout["windows"]))
        print("Commits per rank", layout["commits"])
        print("Largest edit", max(abs(b["edit_energy"]) for r in studies
                                  for b in r["history"]["blocks"]))
        for key in ("min_pressure", "max_budget", "max_gcl"):
            op = min if key == "min_pressure" else max
            print(key, op(r["history"][key] for r in studies))
        for key in studies[0]["history"]["peak_divergence"]:
            print(key, max(r["history"]["peak_divergence"][key] for r in studies))
        for i in range(4):
            mixed, fine = (studies[j]["history"] for j in (i, i+4))
            print(case(i)[0], "mixed minus fine change in energy",
                  mixed["sum_evolution"] - fine["sum_evolution"])
    else:
        unittest.main()
