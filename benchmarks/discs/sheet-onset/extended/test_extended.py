"""Synthetic onset replay controls. No simulation or archived data required."""
import gzip
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import extended as e

OLD, NEW = "a"*64, "b"*64
CASE = ("g2", "lead", 256)


def stream(stop, binary=NEW):
    rows = [e.header(*CASE, stop, binary), "COLUMNS ...\n", "THERM 0 0 ...\n", "FINE 0 0 ...\n"]
    for i in range(6, stop+1, 6):
        digest = str(i//6)+binary[1:]
        rows += [f"TRY {i} 0.00390625 face 1 {digest} {digest}\n", f"LIMIT {i} 1 ...\n",
                 f"TRY {i} 0.001953125 ok 3 - -\n", f"THERM {i} ...\n", f"FINE {i} ...\n",
                 f"ROW {i} ...\n", "CELLS 1\n", "CELL 1 0 0 0 1\n", f"CHECKPOINT {digest}\n"]
    return rows+[f"COMPLETE {digest}\n"]


def record(i):
    row = dict.fromkeys(e.o.COLUMNS, 0.)
    row.update(t=i/64, steps=i*4, pressure=1., cooled=i/1280, q=1., alpha=1/90,
               gravity=1/30, variance=.02, variance_y=.01)
    return row


def sheet_cases():
    cases = {}
    for key, (_, mode, _, stop) in e.inventory(18).items():
        samples = {rate: dict(start=stop-6, end=stop, gravity=.05, viscous=.1,
                              fraction_y=.2, transport=.05 if mode == "axis" else .15)
                   for rate in ("16", "32", "64")}
        cases[key] = dict(windows={f"{stop-6}-{stop}": dict(samples=samples)})
    return cases


class Extended(unittest.TestCase):
    def test_physical(self):
        new, old = stream(6), stream(6, OLD)

        def replay(lines):
            return list(e.physical(iter(lines), iter(old), *CASE, NEW, OLD))

        self.assertEqual(replay(new), new)
        for i in range(len(new)):
            changed = new.copy()
            changed[i] = changed[i].replace(" ", "  ", 1)
            with self.assertRaises(ValueError):
                replay(changed)
        changed = new.copy()
        changed[4] = changed[4].replace(NEW[1:], OLD[1:], 1)
        with self.assertRaises(ValueError):
            replay(changed)
        for lines in (new[:-1], new+["extra\n"], old):
            with self.assertRaises(ValueError):
                replay(lines)

    def test_prefix(self):
        for stop in (12, 18):
            short, long = stream(stop-6), stream(stop)

            def replay(prior, current):
                return list(e.prefix(iter(current), iter(prior), *CASE, stop, NEW))

            self.assertEqual(replay(short, long), long)
            for i in range(len(short)-1):
                changed = long.copy()
                changed[i] = changed[i].replace(" ", "  ", 1)
                with self.assertRaises(ValueError):
                    replay(short, changed)
            for other in (short[:-1], short+["extra\n"], stream(stop-6, OLD),
                          short[:-1]+[f"COMPLETE {OLD}\n"]):
                with self.assertRaises(ValueError):
                    replay(other, long)
            # A different valid digest would pass a cross-build physical match.
            with self.assertRaises(ValueError):
                replay(short, [long[0]]+stream(stop, OLD)[1:])

    def test_inventory(self):
        cases = e.inventory(18)
        jobs = {k: dict(args=[]) for k in cases}
        jobs["test"] = dict(args=["python3", "-B", "test_extended.py"])
        for through, count, windows in ((6, 12, 7), (12, 24, 15), (18, 36, 23)):
            self.assertEqual(len(e.check_inventory(jobs, cases, through)), count)
            self.assertEqual(len(e.spans(through)), windows)
        self.assertTrue({"0-6", "0-12", "0-18", "6-12", "12-18", "17-18"} <= e.spans(18))
        missing = set(cases)-{"g53-phase-512-12"}
        for receipts, archives in ((jobs, missing), ({k: jobs[k] for k in missing}, missing),
                                     (jobs, set(cases)|{"extra"})):
            with self.assertRaises(ValueError):
                e.check_inventory(receipts, archives, 18)
        with self.assertRaises(ValueError):
            e.inventory(24)

    def test_replay(self):
        h = e.c.History(2.)
        h.steps = [dict(t=i/256, pressure=1., cooled=i/5120, error=0.) for i in range(18*256+1)]
        h.fine = [record(i) for i in range(18*64+1)]

        def legacy():
            return dict(windows=e.d.windows(h.fine[::4], 2., 18), samples=289, steps=4608,
                        checkpoints=dict.fromkeys((6, 12, 18)),
                        reconstruction_max=dict.fromkeys((0, 6, 12, 18)))

        result = e.measure(h, legacy(), 18)
        self.assertTrue(result["passed"])
        self.assertEqual(result["max_abs_source_error"], 0.)
        self.assertEqual(result["cumulative_source_error"], 0.)
        self.assertEqual(result["windows"]["6-12"]["accepted"]["steps"], 1536)
        for rate in e.RATES:
            row = result["windows"]["12-18"]["samples"][rate]
            self.assertAlmostEqual(row["integrated_variance"], .12)
            self.assertAlmostEqual(row["fraction_y"], .5)
        incomplete = legacy()
        del incomplete["windows"]["0-12"]
        with self.assertRaises(ValueError):
            e.measure(h, incomplete, 18)
        # A fine-only sample cannot be silently lost in the coarse prefix.
        h.fine[17*64+1]["pressure"] += .1
        result = e.measure(h, legacy(), 18)
        self.assertFalse(result["passed"])
        self.assertTrue(result["windows"]["17-18"]["samples"]["16"]["passed"])
        self.assertFalse(result["windows"]["17-18"]["samples"]["64"]["passed"])
        h.steps.pop()
        with self.assertRaises(ValueError):
            e.measure(h, legacy(), 18)

    def test_screens(self):
        cases = sheet_cases()
        self.assertEqual(e.transport(cases, 6), ({}, None))
        screens, score = e.transport(cases, 18)
        self.assertEqual(len(screens), 32)
        self.assertTrue(score)
        cases["g2-axis-512-12"]["windows"]["6-12"]["samples"]["32"]["transport"] = .15
        screens, score = e.transport(cases, 12)
        self.assertEqual(len(screens), 16)
        self.assertIsNone(score)
        self.assertFalse(screens["g2-lead-512-12/6-12/32"]["tests"]["above_axis"])
        self.assertTrue(screens["g2-lead-256-12/6-12/32"]["passed"])
        self.assertFalse(e.transport(cases, 18)[1])
        samples = cases["g53-phase-256-18"]["windows"]["12-18"]["samples"]
        samples["64"].update(gravity=0., fraction_y=.1, transport=.1)
        checks = e.transport(cases, 18)[0]["g53-phase-256-18/12-18/64"]["tests"]
        self.assertEqual(checks, dict(positive_gravity=False, above_viscous=False,
                                      above_axis=True, structure=False))
        samples["64"]["end"] = 12
        with self.assertRaises(ValueError):
            e.transport(cases, 18)

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lines = stream(12)
            raw = "".join(lines).encode()
            packed = gzip.compress(raw)
            (root/"g2-lead-256-12.txt.gz").write_bytes(packed)
            args = ["timeout", "5400", "./solver", "cadence", "g2", "lead", "256", "12"]
            job = dict(args=args, inputs={"solver": NEW}, return_code=0, cpu=1, threads=1,
                       resources=["x86_64", "1", "max 100000", "2147483648"], memory="2Gi",
                       compression="gzip", trailing_lfs_removed=1,
                       output_sha256=sha256(raw+b"\n").hexdigest(),
                       archived_sha256=sha256(packed).hexdigest())
            self.assertEqual(list(e.packet(root, job, NEW, *CASE, 12)), lines)
            for change in (dict(threads=2), dict(memory="1Gi"), dict(return_code=1),
                           dict(args=args[:-1]+["6"]), dict(inputs={"solver": OLD}),
                           dict(trailing_lfs_removed=0), dict(archived_sha256=OLD)):
                with self.assertRaises(ValueError):
                    list(e.packet(root, dict(job, **change), NEW, *CASE, 12))


if __name__ == "__main__":
    unittest.main()
