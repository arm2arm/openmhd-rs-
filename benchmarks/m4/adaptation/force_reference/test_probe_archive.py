"""Bind the force diagnostics to the earlier adaptive gas and particle states."""
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live_checkpoint import Reader, inspect_state
from verify_density import history
from verify_live import LIVE

BASE = Path(__file__).resolve().parents[4] / "tests/reference/m4_adaptation"
PROBE = "38f6c1c044a5399f017146cfe4cd539af9886956a42703d3a462a02e926c5a1a"
SHA = "e860e97bc2eca1319985eb764edf16eb7375fc5dcf752f9f6dd9be1a1be54ecf"
KEYS = {"4-one": "coarse-1", "8-one": "pilot", "16-one": "refined-1", "8-end": "serial"}


def payload(data):
    """Compare native sections after verifying each envelope and executable."""
    outer = Reader(data, 1)
    name = outer.section()
    pm = outer.take("QdB")
    state = Reader(outer.section(), 1)
    settings = state.section()
    clock = state.take("BQ")
    adaptive = Reader(state.section(), 0x4D34414400000001)
    state.finish()
    allocator = adaptive.section()
    moving = Reader(adaptive.section(), 0x4D344D5600000001)
    adaptive.finish()
    gas = Reader(moving.section(), 0x4D32433300000001)
    configuration = gas.section()
    gas.section()  # inspect_state checks the executable against the appropriate build
    return (name, pm, settings, clock, allocator, configuration, gas.data[gas.at:],
            moving.data[moving.at:], outer.data[outer.at:])


class ForceArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = BASE / "76b497b565/forces.zip"
        if sha256(source.read_bytes()).hexdigest() != SHA:
            raise ValueError("changed force evidence")
        with ZipFile(source) as bundle:
            cls.files = {name: bundle.read(name) for name in bundle.namelist()}
        cls.records = json.loads(cls.files["comparisons.json"])

    def test_four_matched_trajectories(self):
        with ZipFile(BASE / "7d8a28da67/live-traces.zip") as old:
            for name, key in KEYS.items():
                n = int(name.split("-")[0])
                trace = self.files[name+".txt"]
                selected = b"".join(row for row in trace.splitlines(True)
                                     if row.startswith((b"FIT ", b"DENSITY ")))
                self.assertEqual(selected, old.read("live/"+key+"/log"))
                blocks = history([row for row in selected.decode().splitlines()
                                  if row.startswith("DENSITY ")], pilot=key != "serial")["blocks"]
                a = self.files[name+".restart"]
                b = old.read("live/"+key+"/result")
                self.assertEqual(inspect_state(a, n, True, False, blocks, PROBE),
                                 inspect_state(b, n, True, False, blocks, LIVE))
                self.assertEqual(payload(a), payload(b))

    def test_census_and_workers(self):
        expected = [(n, "one", 0) for n in (4, 8, 16)]+[(8, "end", i) for i in range(16)]
        self.assertEqual([(r["side"], r["stop"], r["index"]) for r in self.records], expected)
        self.assertEqual(self.records[1]["bands"], self.records[3]["bands"])
        self.assertEqual([r["cells"] for r in self.records[3:]],
                         [63, 62, 61, *range(62, 73), 72, 72])
        jobs = {}
        for r in self.records:
            name = str(r["side"])+"-"+r["stop"]
            self.assertEqual(r["trace"], sha256(self.files[name+".txt"]).hexdigest())
            self.assertEqual(r["checkpoint"], sha256(self.files[name+".restart"]).hexdigest())
            self.assertEqual(len(r["jobs"]), 2)
            self.assertEqual(jobs.setdefault(name, r["jobs"]), r["jobs"])
        self.assertEqual(len({j for pair in jobs.values() for j in pair}), 8)

    def test_band_sums_and_implementation(self):
        for r in self.records:
            self.assertTrue(0 <= r["quadrature"] < 1e-10)
            self.assertEqual(set(r["replay"]), {"volume", "transport"})
            self.assertTrue(all(0 <= e < 1e-10 for e in r["replay"].values()))
            self.assertEqual(set(r["bands"]), {"1", str(r["side"]//2-1)})
            for result in r["bands"].values():
                for source in ("gas", "dm", "total"):
                    for target in ("gas", "dm"):
                        ref, volume, fitted = [result[k][source][target]
                                               for k in ("reference", "volume", "transport")]
                        self.assertTrue(all(isfinite(x) and x >= 0 for x in (ref, volume, fitted)))
                        delta = result["delta"][source][target]
                        self.assertTrue(isclose(fitted-volume, delta, abs_tol=1e-13))
                self.assertLess(abs(result["delta"]["dm"]["dm"]), 1.e-10)

    def test_retain_mixed_outcome(self):
        for band, counts in (("1", (16, 16)), ("3", (6, 16))):
            for species, count in zip(("gas", "dm"), counts):
                self.assertEqual(sum(r["bands"][band]["delta"]["total"][species] < 0
                                     for r in self.records[3:]), count)
        for species in ("gas", "dm"):
            self.assertGreater(self.records[0]["bands"]["1"]["delta"]["total"][species], 0)
        self.assertGreater(self.records[2]["bands"]["1"]["delta"]["total"]["gas"], 0)


if __name__ == "__main__":
    unittest.main()
