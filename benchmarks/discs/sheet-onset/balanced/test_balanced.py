"""Synthetic controls for balanced sheet releases. No simulation or archived input required."""
import gzip
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import balanced as b


OLD, NEW = "a"*64, "b"*64
CASE = ("g2", "lead", 256)


def unit(j):
    row = dict.fromkeys(b.s.FIELDS, 0.)
    row.update(unit=j, first_step=256*(j-1)+1, last_step=256*j, gravity=.05, gravity_work=.05,
               lab=.05, peculiar=.05, d_shear_work=.05, d_gravity_work=.05)
    return row


def capture(end):
    lines = [b.e.header(*CASE, end, NEW), "COLUMNS ...\n", "THERM 0 ...\n", "FINE 0 ...\n", "ROW 0 0 ...\n"]
    for j in range(1, end+1):
        u = unit(j)
        lines += [f"ROW {j} {256*j} ...\n", f"WORK {j} {u['first_step']} {u['last_step']} "
                  +" ".join(str(u[k]) for k in b.s.FIELDS)+"\n"]
        if j % 6 == 0:
            digest = str(j//6)*64
            lines += ["CELLS 1\n", "CELL 1 0 0 0 2\n", f"CHECKPOINT {digest}\n"]
    return lines+[f"COMPLETE {digest}\n"]


def measurements(end, spike=0., stress=1/30):
    h = b.e.c.History(2.)
    h.steps = [dict(t=i/256, pressure=1.+(spike if i == 16 else 0.), cooled=i/5120, error=0.)
               for i in range(end*256+1)]
    for i in range(end*64+1):
        row = dict.fromkeys(b.e.o.COLUMNS, 0.)
        row.update(steps=4*i, t=i/64, cooled=i/1280, pressure=h.steps[4*i]["pressure"],
                   gravity=stress, variance=1., variance_y=.25)
        h.fine.append(row)
    legacy = dict(steps=end*256, samples=end*16+1, windows=b.e.d.windows(h.fine[::4], 2., end),
                  checkpoints={j: str(j//6)*64 for j in range(6, end+1, 6)},
                  reconstruction_max=dict.fromkeys(range(0, end+1, 6), 0.))
    ledger = b.Ledger(end)
    ledger.work = [unit(j) for j in range(1, end+1)]
    ledger.lab = [2.]*(end//6)
    return ledger, h, b.e.measure(h, legacy, end)


class Balanced(unittest.TestCase):
    def test_inventory(self):
        jobs = {k: dict(args=[], group=f"bsh27r{v[-1]}") for k, v in b.e.inventory(18).items()}
        jobs["control"] = dict(args=["./solver", "tests::control", "--exact"], group="bsh27t")
        files = set(jobs)-{"control"}
        for end in (6, 12, 18):
            self.assertEqual(len(b.inventory(jobs, files, end)), 2*end)
        for invalid in (files-{"g53-phase-512-6"}, files|{"surplus"}):
            with self.assertRaises(ValueError):
                b.inventory(jobs, invalid, 6)
        jobs["wrong"] = dict(args=["timeout", "5400", "./solver", "balanced"], group="extra")
        with self.assertRaises(ValueError):
            b.inventory(jobs, files, 18)

    def test_native_receipt(self):
        lines = capture(6)
        raw = "".join(lines).replace("SHEET_CADENCE_V1", "SHEET_BALANCED_V1").encode("ascii")
        args = ["timeout", "5400", "./solver", "balanced", "g2", "lead", "256", "6"]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for lfs in (0, 1):
                packed = gzip.compress(raw[:len(raw)-lfs])
                (directory/"g2-lead-256-6.txt.gz").write_bytes(packed)
                job = dict(args=args, inputs={"solver": NEW}, return_code=0, cpu=1, threads=1,
                           group="bsh27r6", memory="2Gi", compression="gzip", trailing_lfs_removed=lfs,
                           resources=["x86_64", "1", "max 100000", "2147483648"],
                           output_sha256=sha256(raw).hexdigest(), archived_sha256=sha256(packed).hexdigest())
                self.assertEqual(list(b.packet(directory, job, NEW, *CASE, 6)), lines)
                for bad in (dict(group="bsh27r12"), dict(args=args[:-1]+["12"]), dict(return_code=False),
                            dict(threads=2), dict(archived_sha256=OLD), dict(output_sha256=OLD),
                            dict(inputs={"solver": OLD}), dict(trailing_lfs_removed=1-lfs)):
                    with self.assertRaises(ValueError):
                        list(b.packet(directory, dict(job, **bad), NEW, *CASE, 6))

    def test_seed_and_native_prefix(self):
        short, long = capture(6), capture(12)
        old = [b.e.header(*CASE, 6, OLD), *short[1:5], "different evolution\n"]
        self.assertEqual(list(b.initial(iter(short), iter(old), *CASE, NEW, OLD)), short)
        for i in range(5):
            corrupt = short.copy()
            corrupt[i] = corrupt[i].replace(" ", "  ", 1)
            with self.assertRaises(ValueError):
                list(b.initial(iter(corrupt), iter(old), *CASE, NEW, OLD))
        self.assertEqual(list(b.e.prefix(iter(long), iter(short), *CASE, 12, NEW)), long)
        for tag in ("WORK", "CELL", "CHECKPOINT"):
            altered = [line.replace(" ", "  ", 1) if line.startswith(tag+" ") else line for line in long]
            with self.assertRaises(ValueError):
                list(b.e.prefix(iter(altered), iter(short), *CASE, 12, NEW))

    def test_unit_order(self):
        lines = capture(6)
        i = lines.index("CELLS 1\n")
        lines[i:i+2] = [f"CELLS {b.e.o.N**2}\n"]+["CELL 1 0 0 0 2\n"]*b.e.o.N**2
        ledger = b.Ledger(6)
        remaining = list(ledger.strip(iter(lines)))
        self.assertEqual(remaining, [line for line in lines if not line.startswith("WORK")])
        self.assertEqual(ledger.work, [unit(j) for j in range(1, 7)])
        self.assertEqual(ledger.lab, [2*b.e.o.N**2/b.s.AREA])
        for wrong in (lines[1:6]+lines[7:], lines[:6]+[lines[6].replace("WORK 1 1", "WORK 1 2")]+lines[7:],
                      [lines[6]]+lines, lines[:-3]+lines[-2:], lines[:-1]+[lines[6]]):
            with self.assertRaises(ValueError):
                list(b.Ledger(6).strip(iter(wrong)))

    def test_work_and_checkpoints(self):
        ledger, h, case = measurements(18)
        result = ledger.measure(h, case, 2.)
        self.assertTrue(case["passed"])
        self.assertEqual(result["windows"].keys(), b.e.spans(18))
        self.assertEqual(result["lab_errors"], {"6": 0., "12": 0., "18": 0.})
        ledger.work[-1]["face"] += .01
        with self.assertRaises(ValueError):
            ledger.measure(h, case, 2.)
        ledger.work[-1] = unit(18)
        ledger.lab[0] += .01
        with self.assertRaises(ValueError):
            ledger.measure(h, case, 2.)
        ledger.lab[0] = 2.
        case["legacy"]["checkpoints"][12] = "1"*64
        with self.assertRaises(ValueError):
            ledger.measure(h, case, 2.)

    def test_measured_failures(self):
        # A single stress-sample pressure spike fails only the 16-interval pressure check.
        ledger, h, case = measurements(6, spike=.02)
        sample = ledger.measure(h, case, 2.)["windows"]["0-1"]["samples"]
        self.assertTrue(case["passed"])
        self.assertFalse(sample["16"]["passed"])
        self.assertTrue(sample["32"]["passed"] and sample["64"]["passed"])
        # Zero sampled shear with the same integrated gravity creates a real energy failure.
        ledger, h, case = measurements(6, stress=0.)
        result = ledger.measure(h, case, 2.)
        self.assertFalse(case["passed"])
        for window in result["windows"].values():
            self.assertFalse(window["passed"])
            for sample in window["samples"].values():
                self.assertAlmostEqual(sample["over_cooling"]["gravity_sampling"], 1.)
                self.assertAlmostEqual(sample["integrated_closure"], 0.)


if __name__ == "__main__":
    unittest.main()
