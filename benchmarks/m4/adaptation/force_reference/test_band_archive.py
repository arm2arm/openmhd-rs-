"""Replay the released matched-band measurements with the standard library."""
from hashlib import sha256
import json
from math import isclose, isfinite
import unittest
from zipfile import ZipFile

from band_records import check_sums, read_bands
from test_probe_archive import BASE, KEYS, PROBE, SHA, history, inspect_state, payload

DRIVER = "f3db318a0ab9be1702f785cf452d4e047203dd39bde995b2f34c7345c2aed3d1"
ARCHIVE = BASE / "925537bb0d/bands.zip"
DIGEST = "5bb3ef93187e8003e1b369a2c2c2e1e32273f2e4f7d5851d5e8989c8aa24ca5f"
METRICS = {"acceleration", "diagonal", "deposited", "potential", "momentum"}


def read(path, pin):
    if sha256(path.read_bytes()).hexdigest() != pin:
        raise ValueError("unrecognized archive")
    with ZipFile(path) as z:
        names = {name+suffix for name in KEYS for suffix in (".txt", ".restart")}
        if set(z.namelist()) != names | {"comparisons.json"} or len(z.namelist()) != 9:
            raise ValueError("invalid archive contents")
        return {key: z.read(key) for key in z.namelist()}


class BandArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = read(BASE / "76b497b565/forces.zip", SHA)
        cls.new = read(ARCHIVE, DIGEST)
        cls.rows = json.loads(cls.new["comparisons.json"])
        cls.prior = json.loads(cls.old["comparisons.json"])

    def test_histories_checksums_and_both_builds(self):
        for name in KEYS:
            side, stop = name.split("-")
            original = self.old[name+".txt"]
            lines = [line for line in original.decode().splitlines() if line.startswith("DENSITY ")]
            blocks = history(lines, pilot=stop == "one")["blocks"]
            a, b = self.old[name+".restart"], self.new[name+".restart"]
            self.assertEqual(inspect_state(a, int(side), True, False, blocks, PROBE),
                             inspect_state(b, int(side), True, False, blocks, DRIVER))
            self.assertEqual(payload(a), payload(b))

    def test_all_closes_and_pairs(self):
        self.assertEqual(len(self.rows), 19)
        self.assertEqual(self.rows[1]["bands"], self.rows[3]["bands"])
        jobs = {}
        for r, prior in zip(self.rows, self.prior, strict=True):
            for key in ("side", "stop", "index", "cells"):
                self.assertEqual(r[key], prior[key])
            name = str(r["side"])+"-"+r["stop"]
            self.assertEqual(len(r["jobs"]), 2)
            self.assertEqual(jobs.setdefault(name, r["jobs"]), r["jobs"])
            self.assertEqual(r["hashes"], dict(
                ordinary=sha256(self.old[name+".txt"]).hexdigest(),
                bands=sha256(self.new[name+".txt"]).hexdigest(),
                result=sha256(self.new[name+".restart"]).hexdigest()))
            self.assertTrue(0 <= r["quadrature"] <= 1e-10)
            self.assertEqual(set(r["bands"]), {"1", str(r["side"]//2-1)})
            for k, band in r["bands"].items():
                self.assertEqual(set(band), {law+"-"+mode for law in ("transport", "volume")
                                             for mode in ("Raw", "Compensated")})
                for law in ("transport", "volume"):
                    for mode in ("Raw", "Compensated"):
                        values = band[law+"-"+mode]
                        self.assertEqual(set(values), METRICS | {"gas", "dm"})
                        self.assertTrue(all(0 <= values[t] <= 1e-10 for t in METRICS))
                        for species in ("gas", "dm"):
                            self.assertTrue(isfinite(values[species]) and values[species] >= 0)
                            if mode == "Raw":
                                old = prior["bands"][k][law]["total"][species]
                                self.assertTrue(isclose(values[species], old, rel_tol=0., abs_tol=1e-10))
        self.assertEqual(len({j for pair in jobs.values() for j in pair}), 8)

    def test_independent_energy_and_momentum_sums(self):
        for name in KEYS:
            masses = []
            for line in self.old[name+".txt"].splitlines():
                parts = line.split()
                if parts[0] == b"FRAME":
                    masses.append([])
                elif parts[0] in (b"GAS", b"DM"):
                    masses[-1].append(float(parts[4]))
            counts = [len(v)-64 for v in masses]
            frames = read_bands(self.new[name+".txt"], int(name.split("-")[0]), counts)
            for frame, mass in zip(frames, masses, strict=True):
                for values in frame.values():
                    check_sums(values, mass)

    def test_reject_incomplete_or_corrupt_samples(self):
        data = self.new["4-one.txt"]
        for bad in (data.replace(b"Raw", b"Compensated", 1), data+b"extra", data.split(b"MODE")[0]):
            with self.assertRaises(ValueError):
                read_bands(bad, 4, [63])
        with self.assertRaisesRegex(ValueError, "net force"):
            check_sums((0., 0., [[1., 0., 0., 0.]]), [1.])
        with self.assertRaisesRegex(ValueError, "mass derivative"):
            check_sums((-1., 0., [[0., 0., 0., 0.]]), [1.])

    def test_improvements_and_regressions(self):
        for law in ("volume", "transport"):
            for i, record in enumerate(self.rows[:3]):
                scores = record["bands"]["1"]
                for species in ("gas", "dm"):
                    improved = scores[law+"-Compensated"][species] < scores[law+"-Raw"][species]
                    self.assertEqual(improved, (i, species) != (0, "dm"))
            for k in ("1", "3"):
                for species in ("gas", "dm"):
                    scores = [r["bands"][k] for r in self.rows[3:]]
                    better = sum(x[law+"-Compensated"][species] < x[law+"-Raw"][species]
                                 for x in scores)
                    self.assertEqual(better, 16)

    def test_point_sampling_control(self):
        for i, record in enumerate(self.rows):
            self.assertEqual(set(record["sampling"]), {"volume", "transport"})
            for law, rows in record["sampling"].items():
                self.assertEqual(set(rows), {"same", "interlaced", "exact"})
                for errors in rows.values():
                    self.assertEqual(set(errors), {"gas", "dm"})
                    self.assertTrue(all(isfinite(x) and x >= 0 for x in errors.values()))
                for species in ("gas", "dm"):
                    baseline = record["bands"]["1"][law+"-Compensated"][species]
                    self.assertAlmostEqual(rows["same"][species], baseline, delta=1e-10)
                    if i >= 3:
                        self.assertLess(rows["interlaced"][species], rows["same"][species])
        coarse = self.rows[0]["sampling"]["transport"]
        self.assertAlmostEqual(coarse["interlaced"]["dm"], 0.09253265, delta=5e-9)
        self.assertLess(coarse["exact"]["dm"], coarse["interlaced"]["dm"])
        self.assertLess(coarse["interlaced"]["gas"], coarse["exact"]["gas"])


if __name__ == "__main__":
    unittest.main()
