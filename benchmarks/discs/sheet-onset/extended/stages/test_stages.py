"""Standard-library analytic controls for signed stage-work bookkeeping."""
import gzip
from hashlib import sha256
import unittest

import stages as s


def unit(j=1):
    # A complete signed budget in exact binary fractions. The potential grows
    # by 1/8, the peculiar gas energy by 3/8 and cooling by 1/8.
    return dict(unit=j, first_step=2*j-1, last_step=2*j,
                reynolds=1/8, trace_adv=1/4, trace_pressure=1/32, riemann=1/4, face=3/8,
                face_seam=-1/32, viscous=1/16, viscous_cell=1/16, gravity=1/16,
                seam=1/4, orbit=-1/8, gravity_work=1/8, background=1/16, lab=1/4, peculiar=1/2,
                max_lab=0., max_peculiar=0., max_viscous=0., d_shear_work=1/16,
                d_seam=1/4, d_orbit=-1/8, d_gravity_work=1/8, d_background=1/16, d_lab=1/8)


def edge(t, duration=1):
    return dict(t=t, steps=2*t, pressure=2.5+(t-duration/2)/4, kinetic=t/8,
                magnetic=0., potential=-.5+t/8, cooled=t/8, blend_work=t/8, gravity_balance=t/8,
                reynolds=1/8, gravity=1/32, viscous=1/16)


def original():
    return dict(storage=1/2, cooling=1/8, shear_power=21/64, residual=19/64,
                pressure_error=0., residual_over_cooling=19/8, blend_over_cooling=1., passed=False)


class Stages(unittest.TestCase):
    def test_inventory(self):
        jobs = {k: dict(args=[]) for k in s.CASES}
        jobs["issubtest"] = dict(args=["./solver", "tests::foo", "--exact", "--nocapture"])
        meta = dict(binaries={"sheet-onset": "b"*64}, revision="f"*40, profile="release",
                    lto="off", codegen_units=16, runs=jobs)
        files = [k+".txt.gz" for k in s.CASES]
        self.assertEqual(s.inventory(meta, files), "b"*64)
        with self.assertRaises(ValueError):
            s.inventory(meta, files[1:])
        with self.assertRaises(ValueError):
            s.inventory(dict(meta, profile="debug"), files)
        jobs["other"] = dict(args=["timeout", "5400", "./solver", "stage-work"])
        with self.assertRaises(ValueError):
            s.inventory(meta, files)

    def test_compressed_receipt(self):
        raw = b"example\n"
        packed = gzip.compress(raw[:-1])
        binary, key = "a"*64, "g2-axis-256-18"
        args = ["timeout", "5400", "./solver", "stage-work", "g2", "axis", "256", "18"]
        job = dict(args=args, inputs={"solver": binary}, cpu=1, threads=1, memory="2Gi",
                   resources=["x86_64", "1", "max 100000", "2147483648"], compression="gzip",
                   trailing_lfs_removed=1, archived_sha256=sha256(packed).hexdigest(),
                   output_sha256=sha256(raw).hexdigest(), return_code=0)
        self.assertEqual(list(s.packet(packed, job, binary, key)), ["example\n"])
        for k, v in (("args", [*args[:3], "cadence", *args[4:]]), ("threads", 2),
                     ("return_code", False), ("inputs", {"solver": "f"*64}), ("trailing_lfs_removed", 0),
                     ("archived_sha256", "f"*64), ("output_sha256", "b"*64)):
            with self.assertRaises(ValueError):
                list(s.packet(packed, dict(job, **{k: v}), binary, key))

    def test_masking(self):
        a, b = "a"*64, "b"*64
        current, previous = s.Witness(), s.Witness()
        retry = "TRY 3 0.00390625 face 2 "
        self.assertEqual(current.physical(retry+a+" "+a+"\n"), previous.physical(retry+b+" "+b+"\n"))
        for bad in (retry+a+" "+b+"\n", retry+b+" "+b+"\n", "CHECKPOINT invalid\n"):
            with self.assertRaises(ValueError):
                current.physical(bad)
        self.assertNotEqual(current.physical("CELL 0 "+a+"\n"), previous.physical("CELL 0 "+b+"\n"))
        for _ in range(3):
            current.physical("CHECKPOINT "+a+"\n")
        with self.assertRaises(ValueError):
            current.physical("COMPLETE "+b+"\n")
        current.physical("COMPLETE "+a+"\n")
        self.assertTrue(current.complete)
        with self.assertRaises(ValueError):
            current.physical("more\n")
        wrong = iter([f"SHEET_CADENCE_V1 g2 axis 256 18 {b}\n"])
        with self.assertRaises(ValueError):
            list(s.matched(wrong, iter(()), "g2", 256, a, b, s.Witness(), []))

    def test_work_order(self):
        lines = ["ROW 0 0\n"]
        for j in range(1, 19):
            u = unit(j)
            lines.extend([f"ROW {j} {2*j}\n", f"WORK {j} {2*j-1} {2*j} "
                          +" ".join(str(u[k]) for k in s.FIELDS)+"\n"])
        saved = []
        self.assertEqual(len(list(s.strip(iter(lines), saved))), 19)
        self.assertEqual(saved, [unit(j) for j in range(1, 19)])
        for bad in (lines[:-1], lines[1:3]+lines, [lines[0], lines[2], lines[1]]+lines[3:],
                    lines[:2]+[lines[2].replace("WORK 1 1", "WORK 1 2")]+lines[3:],
                    lines[:2]+[lines[2].replace("0.125", "nan")]+lines[3:]):
            with self.assertRaises(ValueError):
                list(s.strip(iter(bad), []))
        for value in (2e-11, -1e-14):
            row = dict(unit(), max_viscous=value)
            with self.assertRaises(ValueError):
                s.parse("WORK 1 1 2 "+" ".join(str(row[k]) for k in s.FIELDS)+"\n", 1, 1, 2)

    def test_identities(self):
        total, errors = s.balance([unit()], edge(0), edge(1), 2.)
        self.assertTrue(all(v == 0 for v in errors.values()))
        self.assertEqual(total["face_seam"], -1/32)
        for k in ("lab", "peculiar", "viscous_cell", "face", "riemann", *s.DELTAS):
            with self.assertRaises(ValueError):
                s.balance([dict(unit(), **{k: unit()[k]+.01})], edge(0), edge(1), 2.)
        for k in ("potential", "cooled", "kinetic", "gravity_balance", "blend_work"):
            with self.assertRaises(ValueError):
                s.balance([unit()], edge(0), dict(edge(1), **{k: edge(1)[k]-.01}), 2.)

    def test_signed_powers(self):
        total, _ = s.balance([unit()], edge(0), edge(1), 2.)
        result = s.decompose(total, [edge(0), edge(1)], 2., original())
        self.assertEqual(result["signed_rates"], dict(advection=1/8, pressure=1/32, riemann=-1/32,
                         blend=1/8, reynolds_sampling=-1/16, viscous_sampling=-1/32,
                         gravity_sampling=1/64, gravity_balance=1/8))
        self.assertEqual(sum(result["over_cooling"].values()), 19/8)
        self.assertEqual(result["integrated_closure"], 0.)
        self.assertFalse(result["original_passed"])
        for bad in (dict(original(), passed=True), dict(original(), residual=.5)):
            with self.assertRaises(ValueError):
                s.decompose(total, [edge(0), edge(1)], 2., bad)

    def test_sampling_and_duration(self):
        # The midpoint in physical time is not the middle sample. The triangle's
        # exact trapezoid area is 1/4 across two units.
        rows = [dict(edge(t, 2), reynolds=r) for t, r in ((0, 0.), (.5, .25), (2, 0.))]
        total, _ = s.balance([unit(), unit(2)], rows[0], rows[-1], 2.)
        result = s.decompose(total, rows, 2., original())
        self.assertEqual(result["signed_rates"]["reynolds_sampling"], -1/16)
        self.assertEqual(result["over_cooling"]["blend"], 1.)
        self.assertEqual(result["integrated_closure"], 0.)
        with self.assertRaises(ValueError):
            s.balance([unit(), dict(unit(2), first_step=2)], rows[0], rows[-1], 2.)
        with self.assertRaises(ValueError):
            s.balance([unit()], rows[0], rows[-1], 2.)

    def test_failed_windows(self):
        cases = {}
        for key in s.CASES:
            windows = {}
            spans = [f"{i}-{i+1}" for i in range(18)]+["0-6", "6-12", "12-18", "0-12", "0-18"]
            for span in spans:
                ok = key+"/"+span not in s.FAILED
                windows[span] = dict(passed=ok, samples={str(k): dict(original_passed=ok) for k in s.RATES})
            cases[key] = dict(windows=windows)
        self.assertEqual(len(s.decisions(cases)), 22)
        key = "g2-axis-256-18"
        self.assertFalse(cases[key]["windows"]["17-18"]["passed"])
        self.assertTrue(cases[key]["windows"]["14-15"]["passed"])
        cases[key]["windows"]["17-18"]["samples"]["32"]["original_passed"] = True
        with self.assertRaises(ValueError):
            s.decisions(cases)
        del cases[key]["windows"]["17-18"]
        with self.assertRaises(ValueError):
            s.decisions(cases)


if __name__ == "__main__":
    unittest.main()
