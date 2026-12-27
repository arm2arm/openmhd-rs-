"""Standalone controls for the onset rejection reader. No archived inputs needed."""
import gzip
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import limits as l


SHA = "a"*64


def signal(step, j, rate, gamma=2.):
    t = (step - 1 + (0., 1., .5)[j-1]) / 256
    # Compute conductance as the two radial pieces and one azimuthal face,
    # including both directions, on a sheet with dx = dy.
    d = (-1.5*t) % 1.
    k = .12*((1-d)+d+(1-d*(1-d)))
    transport = 256*(.004*1.2 + (gamma-1)*k)/.8
    return f"LIMIT {step} {j} {t} 128 {rate} {transport} 0.8 1.2 {k}"


def capture(stop=18, failed_stage=2):
    rows = []
    lines = [f"SHEET_LIMITS_V1 g2 lead {SHA}"]

    def sample(step):
        record = dict.fromkeys(l.COLUMNS, 0.)
        record.update(t=step/256, steps=step, density=1., pressure=.045, rho_min=.8, rho_max=1.2,
                      p_min=.045, p_max=.045, viscous=.0015, cooled=.00225*step/256)
        rows.append(record)
        lines.append("ROW " + " ".join(str(record[c]) for c in l.COLUMNS))

    sample(0)
    for step in range(1, stop):
        for j in (1, 2, 3):
            lines.append(signal(step, j, 100+j))
        if step % 16 == 0:
            sample(step)
    for j in range(1, failed_stage):
        lines.append(signal(stop, j, 125))
    lines.append(signal(stop, failed_stage, 220))
    lines.append(f"REJECT {stop} {failed_stage} {(stop-1)/256} {SHA} {SHA}")
    return lines, rows


def replay(lines, rows, stop=18):
    return l.read(("\n".join(lines)+"\n").encode(), "g2", "lead", SHA, stop, rows)


class Limits(unittest.TestCase):
    def test_rates(self):
        for gamma in (2., 5/3):
            for step in (1, 257, 1025):
                row, errors = l.stage(signal(step, 1, 100, gamma).split(), step, 1, gamma)
                self.assertAlmostEqual(row["conductance"], .21 if step == 257 else .24)
                self.assertAlmostEqual(row["viscous_cost"], .006)
                self.assertAlmostEqual(row["thermal_cost"], (gamma-1)*row["conductance"]/.8)
                self.assertAlmostEqual(row["total"], 100/256 + row["viscous_cost"] + row["thermal_cost"])
                self.assertLess(max(errors.values()), 1e-14)
        # A rounded threshold tie cannot establish the first failed stage.
        edge = (.9-.306)*256
        with self.assertRaises(ValueError):
            l.stage(signal(1, 1, edge).split(), 1, 1, 2.)

    def test_sequence(self):
        for j in (1, 2, 3):
            result = replay(*capture(failed_stage=j))
            self.assertTrue(result["passed"] and result["rollback"]["identical"])
            self.assertEqual(result["accepted_steps"], 17)
            self.assertEqual(result["accepted_stages"], 51)
            self.assertEqual(result["evaluated_stages"], 51+j)
            self.assertEqual(result["samples"], 2)
            self.assertEqual(result["last_sample"]["steps"], 16)
            self.assertEqual(result["rejected"]["stage"], j)
            self.assertEqual(result["last_accepted_time"], 17/256)
            self.assertLess(result["peak_accepted"]["total"], .9)
            self.assertGreater(result["rejected"]["total"], .9)
            self.assertLess(result["rejected"]["signal_cost"], .9)
            self.assertFalse(result["rejected"]["signal_alone_exceeds"])
            self.assertFalse(result["rejected"]["transport_alone_exceeds"])
            self.assertEqual(len(result["passed_trial_stages"]), j-1)
            if j > 1:
                self.assertGreater(result["peak_before_rejection"]["total"], result["peak_accepted"]["total"])
        result = replay(*capture(stop=257), stop=257)
        self.assertEqual(result["complete_windows"], 1)
        self.assertTrue(result["windows"][0]["passed"])

    def test_corruption(self):
        lines, rows = capture()
        for damaged in (lines[1:], lines[:-1], lines+["extra"], lines[:3]+lines[4:],
                        lines[:2]+lines[3:4]+lines[2:3]+lines[4:], lines[:50]+lines[51:]):
            with self.assertRaises(ValueError):
                replay(damaged, rows)
        # Bad reference, state, time, owner, signal, transport, density,
        # conductance, first failed stage, and rollback witness.
        for index, field, value in ((0, 3, "b"*64), (1, 3, "1.01"), (1, -1, "nan"),
                                    (2, 3, "0.001"), (2, 4, "16384"), (2, 5, "0"),
                                    (2, 5, "220"), (2, 6, "99"), (2, 7, "0"),
                                    (2, 9, ".23"), (-2, 5, "100"), (-1, 2, "3"),
                                    (-1, 3, "0"), (-1, -1, "b"*64)):
            with self.subTest(index=index, field=field, value=value):
                changed = lines.copy()
                parts = lines[index].split()
                parts[field] = value
                changed[index] = " ".join(parts)
                with self.assertRaises(ValueError):
                    replay(changed, rows)

    def test_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for old in (True, False):
                raw = b"capture"
                data = gzip.compress(raw, mtime=0) if old else raw
                key = "g2-lead-6" if old else "g2-lead"
                (directory / (key+(".txt.gz" if old else ".txt"))).write_bytes(data)
                args = ["g2", "lead", "6"] if old else ["limits", "g2", "lead"]
                job = dict(args=["timeout", "1800", "./solver", *args], inputs={"solver": SHA},
                           cpu=1, threads=1, memory="2Gi", return_code=int(old),
                           archived_sha256=sha256(data).hexdigest(), trailing_lfs_removed=1,
                           output_sha256=sha256(raw+b"\n").hexdigest())
                if old:
                    job["compression"] = "gzip"
                self.assertEqual(l.packet(directory, key, job, SHA, args, old), raw)
                for damage in (dict(threads=2), dict(archived_sha256=SHA), dict(output_sha256=SHA),
                               dict(trailing_lfs_removed=0), dict(return_code=int(not old)),
                               dict(inputs={"solver": "other"}), dict(args=job["args"][:-1])):
                    with self.assertRaises(ValueError):
                        l.packet(directory, key, {**job, **damage}, SHA, args, old)


if __name__ == "__main__":
    unittest.main()
