"""Verify the frozen lattice sweep and regenerate its published summary."""
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

from test_band_archive import ARCHIVE, DIGEST, read

SWEEP = ARCHIVE.with_name("sampling.zip")
PIN = "80b5e7210ca72d35737120de5e34859876e086f80ade729f148a75a84d116c34"
EPS = 1e-10
QUANTITIES = ("gas", "dark matter", "binding energy")
RULES = ("one", "two", "eight")


def samples():
    if sha256(SWEEP.read_bytes()).hexdigest() != PIN:
        raise ValueError("unrecognized lattice results")
    with ZipFile(SWEEP) as z:
        if z.namelist() != ["sampling.json"]:
            raise ValueError("invalid archive contents")
        return json.loads(z.read("sampling.json"))


def unique(data):
    # The 8³ short pilot and first close have the same bands.
    for r in data[:1]+data[2:]:
        for k, band in r["bands"].items():
            for law, values in band["errors"].items():
                yield r["side"], r["index"], int(k), law, values


def changes(data, rule, j):
    gains = losses = total = 0
    worst_gains = cases = 0
    for *_, values in unique(data):
        before, after = values["one"], values[rule]
        for x, y in zip(before, after, strict=True):
            gains += y[j] < x[j]-EPS
            losses += y[j] > x[j]+EPS
            total += 1
        worst_gains += max(z[j] for z in after) < max(z[j] for z in before)-EPS
        cases += 1
    return gains, total-gains-losses, losses, worst_gains, cases


def table(rows):
    lines = ["| Grids | Error | Smaller | Tied | Larger | Smaller maximum |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for rule in RULES[1:]:
        for j, name in enumerate(QUANTITIES):
            good, tied, bad, reduced, count = changes(rows, rule, j)
            lines.append(f"| {rule.title()} | {name} | {good} | {tied} | {bad} | {reduced}/{count} |")
    lines += ["", "| Grid | K | One | Two | Eight |", "| --- | ---: | ---: | ---: | ---: |"]
    for n, index, k, law, values in sorted(unique(rows), key=lambda group: group[:4]):
        if law == "transport" and index == 0:
            numbers = [max(r[1] for r in values[rule]) for rule in RULES]
            lines.append(f"| {n}³ | {k} | " + " | ".join(f"{d:.6f}" for d in numbers) + " |")
    return "\n".join(lines)


class PlacementArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = samples()
        cls.old = json.loads(read(ARCHIVE, DIGEST)["comparisons.json"])

    def test_baselines_and_all_lattice_offsets(self):
        self.assertEqual(len(self.rows), 19)
        self.assertEqual(self.rows[1]["bands"], self.rows[3]["bands"])
        self.assertEqual(sum(1 for _ in unique(self.rows)), 70)
        for r, p in zip(self.rows, self.old, strict=True):
            for key in ("side", "stop", "index"):
                self.assertEqual(r[key], p[key])
            self.assertEqual(r["ordinary"], p["hashes"]["ordinary"])
            self.assertEqual(set(r["bands"]), set(p["bands"]))
            for k, b in r["bands"].items():
                self.assertTrue(0 <= b["refinement"] <= EPS)
                self.assertEqual(set(b["errors"]), {"transport", "volume"})
                for law, values in b["errors"].items():
                    self.assertEqual(set(values), set(RULES))
                    for rule, rows in values.items():
                        self.assertEqual(len(rows), 64)
                        for i, row in enumerate(rows):
                            self.assertEqual(len(row), 3)
                            self.assertTrue(all(isfinite(d) and d >= 0 for d in row))
                            # A half-step changes bit 1 in the base-four index on that axis.
                            masks = {"one": (), "two": (42,), "eight": (32, 8, 2)}
                            for mask in masks[rule]:
                                for j, value in enumerate(row):
                                    self.assertAlmostEqual(value, rows[i ^ mask][j], delta=EPS)
                    for j, species in enumerate(("gas", "dm")):
                        x = p["bands"][k][law+"-Compensated"][species]
                        self.assertAlmostEqual(values["one"][0][j], x, delta=EPS)
                        if k == "1":
                            y = p["sampling"][law]["interlaced"][species]
                            self.assertAlmostEqual(values["eight"][0][j], y, delta=EPS)

    def test_regressions_and_maxima(self):
        for rule, worse in (("two", 652), ("eight", 649)):
            for j, n in enumerate((0, 2, worse)):
                self.assertEqual(changes(self.rows, rule, j), (4480-n, 0, n, 70, 70))
            bad = [(n, index, k, law, i) for n, index, k, law, group in unique(self.rows)
                   for i, (x, y) in enumerate(zip(group["one"], group[rule], strict=True))
                   if y[1] > x[1]+EPS]
            self.assertEqual(sorted(bad), [(4, 0, 1, law, 63) for law in ("transport", "volume")])

    def test_published_tables(self):
        report = Path(__file__).with_name("SAMPLING.md").read_text()
        self.assertIn(table(self.rows), report)


if __name__ == "__main__":
    if sys.argv[1:] == ["--tables"]:
        print(table(samples()))
    else:
        unittest.main()
