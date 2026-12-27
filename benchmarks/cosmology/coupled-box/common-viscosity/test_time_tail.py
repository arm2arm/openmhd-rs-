"""Synthetic time-tail controls. No simulation or archived data is needed."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_common as c
import refinement as r
import time_tail as t


def ledger(clock):
    """Minimal zero records to exercise interval identity and continuity only."""
    lines = [f"C2_COMMON_VISCOSITY_V1 drift scaled 16 {clock} {r.portable_k0()}"]
    stop = clock//192
    for j in range(1, stop+1):
        lines.append(f"STEP {j} " + " ".join(map(str, c.factors(j, clock))))
        for tag in "START FIELD0 OPEN FLUX BEFORE AFTER SCALE PLANE RIGHT FIELD1 KICK FINAL".split():
            if tag == "SCALE":
                lines.append("SCALE 0 0")
            else:
                size = {"FIELD0": 8, "FIELD1": 8, "PLANE": 10, "RIGHT": 4}.get(tag, 5)
                lines.extend(f"{tag} {i}" + " 0"*size for i in range(16))
        lines.append(f"DONE {j}")
    return "\n".join(lines + [f"END {stop}"])


def interval(gains, deficits):
    before = [(1., 0., 0., 0., 2.)]*16
    after = [(1., 0., 0., 0., 2.+gains.get(i, 0.)) for i in range(16)]
    records = [(2.+deficits.get(i, 0.), 2., deficits.get(i, 0.), 0., 0., 0., gains.get(i, 0.))
               for i in range(16)]
    return dict(BEFORE=before, AFTER=after, PLANE=records)


def case(clock, gains, physical=True):
    planes = [dict(plane=i, fraction_thermal=gains.get(i, 0.), deficit_fraction=0.,
                   excess_fraction=gains.get(i, 0.)) for i in range(16)]
    return dict(clock=clock, a=r.END, physical_pass=physical, initial_thermal=4.,
                fraction_thermal=sum(gains.values()), deficit_fraction=0.,
                excess_fraction=sum(gains.values()), planes=planes)


class TimeTail(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(t.NEW), 8)
        self.assertEqual(t.SHARED, ["drift-scaled-16-1536", "linear-scaled-16-1536"])
        with TemporaryDirectory() as root:
            directory = Path(root)
            previous = directory / "refinement"
            previous.mkdir()
            pins = {}
            for name in t.PRIOR:
                pins[name] = {}
                for ext, key in (("csv", "csv_sha256"), ("visc", "ledger_sha256")):
                    path = previous / f"{name}.{ext}"
                    path.write_bytes(path.name.encode()+b"\n")
                    pins[name][key] = c.digest(path)
            for name in t.NEW:
                for ext in ("csv", "visc"):
                    path = directory / f"{name}.{ext}"
                    path.write_bytes(path.name.encode()+b"\n")
            t.inventory(directory, previous, pins)
            extra = directory / "drift-scaled-16-768.csv"
            extra.write_bytes(b"")
            with self.assertRaises(ValueError):
                t.inventory(directory, previous, pins)
            extra.unlink()
            for name in t.SHARED:
                for ext in ("csv", "visc"):
                    path = directory / f"{name}.{ext}"
                    raw = path.read_bytes()
                    path.unlink()
                    with self.assertRaises(ValueError):
                        t.inventory(directory, previous, pins)
                    path.write_bytes(raw.replace(b"\n", b"\r\n"))
                    with self.assertRaises(ValueError):
                        t.inventory(directory, previous, pins)
                    path.write_bytes(raw)
            (previous / "linear-scaled-16-192.visc").write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                t.inventory(directory, previous, pins)
            raw = previous / "linux-audit.txt"
            raw.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "changed Linux"):
                t.read_archive(raw)

    def test_epochs(self):
        for count, stop in ((1536, 8), (3072, 16), (6144, 32), (12288, 64)):
            text = ledger(count)
            steps = t.intervals(text, "drift", count)
            self.assertEqual(len(steps), stop)
            self.assertEqual(steps[-1]["STEP"][1], r.END)
        for old, new in (("END 64", "END 32"), ("STEP 64 ", "STEP 63 "),
                         ("FIELD1 4 0 ", "FIELD1 4 1 "), ("scaled 16", "full 16"),
                         ("drift scaled", "linear scaled"), ("scaled 16", "scaled 32")):
            with self.assertRaises(ValueError):
                t.intervals(text.replace(old, new, 1), "drift", 12288)
        with self.assertRaises(ValueError):
            t.intervals(ledger(576), "drift", 576)

    def test_planes(self):
        steps = [interval({0: 0.75, 4: 0.25}, {0: 0.5}),
                 interval({0: 0.5, 1: 0.25}, {0: 0.25, 1: 0.25})]
        report = dict(initial_thermal=4., dissipated=1.75, required_heat=1., excess_heat=0.75)
        planes = t.breakdown(steps, report)
        self.assertEqual(planes[0], dict(plane=0, deficit_steps=2, fraction_thermal=1.25/4,
                                         deficit_fraction=0.75/4, excess_fraction=0.5/4))
        self.assertEqual(planes[1]["deficit_steps"], 1)
        self.assertEqual(planes[4]["deficit_steps"], 0)
        self.assertEqual(planes[4]["excess_fraction"], 0.25/4)
        self.assertEqual(planes[15]["fraction_thermal"], 0.)
        for k in ("dissipated", "required_heat", "excess_heat"):
            with self.assertRaisesRegex(ValueError, "plane totals"):
                t.breakdown(steps, {**report, k: report[k]+2e-14})
        steps[0]["PLANE"][0] = (*steps[0]["PLANE"][0][:6], 0.5)
        with self.assertRaisesRegex(ValueError, "recorded plane totals"):
            t.breakdown(steps, report)

    def test_changes(self):
        coarse = case(1536, {1: 0.5, 3: 0.125})
        fine = case(3072, {1: 0.125, 3: 0.375, 4: 0.125})
        diff = t.change(coarse, fine)
        self.assertEqual(diff["fraction_thermal"], 0.)
        self.assertEqual(diff["by_absolute_heat"][:3], [1, 3, 4])
        self.assertEqual(diff["planes"][1]["fraction_thermal"], -0.375)
        self.assertEqual(diff["planes"][3]["excess_fraction"], 0.25)
        for bad in (dict(fine, clock=6144), dict(fine, a=0.25), dict(fine, fraction_thermal=1.),
                    dict(fine, planes=fine["planes"][::-1])):
            with self.assertRaises(ValueError):
                t.change(coarse, bad)

    def test_ladders(self):
        def verdict(values, physical=True):
            rows = {r.key("linear", 16, clock): case(clock, {7: value}, physical or j != 2)
                    for j, (clock, value) in enumerate(zip(t.CLOCKS, values))}
            return t.ladder(rows, "linear", t.CLOCKS)

        good = (1., 0.5, 0.75, 0.625)
        self.assertTrue(verdict(good)["passed"])
        self.assertEqual(verdict(good)["absolute_changes"], [0.5, 0.25, 0.125])
        physical = verdict(good, False)
        self.assertTrue(physical["clock_pass"])
        self.assertFalse(physical["physical_pass"])
        self.assertFalse(physical["passed"])
        for bad in ((1., 0.5, 1., 0.75), (1., 0.5, 0.25, 0.), (1., 1.125, 1., 1.5)):
            self.assertTrue(verdict(bad)["physical_pass"])
            self.assertFalse(verdict(bad)["clock_pass"])
            self.assertFalse(verdict(bad)["passed"])


if __name__ == "__main__":
    unittest.main()
