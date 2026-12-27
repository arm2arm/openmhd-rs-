"""Synthetic controls for the accepted-record comparison, independent of archived data."""
from hashlib import sha256
import unittest

import compare as c
from compare import m


def wire(clock=192, end=128, accepted=None):
    """Two-label syntax fixture for the original-record reader, without force integration."""
    count = clock*end//192
    header = f"STREAM_V1 2 {clock} {count} {m.EPS} {m.GAMMA} {m.K0}"
    rows = [header, "INITIAL 0 0 0 0 0 0 0", "INITIAL 1 0 0 0 0 0 0"]
    for j in range((count if accepted is None else accepted)+1):
        a = m.A0
        if j:
            factors = m.factors(j, clock)
            a = factors[1]
            row = " ".join(map(str, factors))
            rows.extend([f"STEP {j} {row} 32 4e-13 0 0 0 0 0 0",
                         "LOAD 0 1 0 0 0", "LOAD 1 1 0 0 0"])
        rows.append(f"STATE {j} {a} 0 0 0 1 0 0")
        for i in range(2):
            rows.append(f"GAS {i} {i/2} 0 .5 .5 1 2 2 1 0 0 0 0 0")
        rows.extend(["DM 0 0.6 1 1 0 0", "DM 1 0.4 -1 1 0 0"])
    rows.append(f"END {count}" if accepted is None else c.ERROR)
    return "\n".join(rows)+"\n"


class Compare(unittest.TestCase):
    def test_initial_bytes(self):
        sample = wire()
        prefix = sample.split("\nSTEP 1 ")[0]+"\n"
        changed = sample.replace(" 32 4e-13 ", " 12 1e-13 ")
        self.assertEqual(c.identical_start(changed, sample), sha256(prefix.encode()).hexdigest())
        for damaged in (sample.replace("INITIAL 0 ", "INITIAL 0  "),
                        sample.replace("DM 1 0.4", "DM 1 .4"), prefix):
            with self.assertRaises(ValueError):
                c.identical_start(damaged, sample)

    def test_terminal_failure(self):
        text = wire(192, 192, 172)
        rows = list(c.original(text, 2, 192, 192))
        self.assertEqual(len(rows), 173)
        self.assertIsNone(rows[0][1])
        report = c.history([s for _, s in rows[1:]], c.ERROR)
        self.assertFalse(report["completed"])
        self.assertEqual(report["steps"], 172)
        self.assertEqual(report["epochs"][-1], rows[-1][0].a)
        for bad in (text.replace(c.ERROR, "END 192"), text+"END 172\n",
                    wire(192, 192, 171), wire(192, 192, 173)):
            with self.assertRaises(ValueError):
                list(c.original(bad, 2, 192, 192))

    def test_full_history(self):
        rows = list(c.original(wire(384, 192), 2, 384, 192))
        report = c.history([s for _, s in rows[1:]])
        self.assertTrue(report["completed"])
        self.assertEqual(report["epochs"], [u.a for u, _ in rows[1:]])
        self.assertEqual(report["iterations"], [32]*384)
        self.assertEqual(report["residuals"], [4e-13]*384)
        self.assertEqual(report["epochs"][-1], .625)

    def test_inventory(self):
        text = wire()
        for before, after in (("2 192 128", "2 192 127"), ("STEP 2 ", "STEP 3 "),
                              ("STATE 2 ", "STATE 1 "), ("4e-13", "6e-13"),
                              ("32 4e-13", "32.5 4e-13"), ("LOAD 1 1", "LOAD 1 nan"),
                              ("STEP 1 0.25", "STEP 1 0.26"), ("END 128", c.ERROR)):
            with self.subTest(before=before), self.assertRaises(ValueError):
                list(c.original(text.replace(before, after, 1), 2, 192, 128))
        with self.assertRaises(ValueError):
            c.compare("", "", 192, 98)

    def test_signed_changes(self):
        rows = c.original(wire(), 2, 192, 128)
        first, _ = next(rows)
        old, step = next(rows)
        new = old._replace(gas=[old.gas[0], old.gas[1]._replace(p=.5, rho=1.5)],
                           dm=[old.dm[0]._replace(q=-2.), old.dm[1]._replace(x=-.1)])
        peaks = {}
        c.changes(peaks, 0, first, first)
        delta = c.changes(peaks, 1, old, new, step, step._replace(iterations=12., dq=1e-13))
        self.assertEqual(delta["step_iterations"], -20)
        self.assertEqual(delta["step_dq"], 1e-13-4e-13)
        self.assertEqual(delta["dm_x"], [0., -.5])
        self.assertEqual(delta["dm_q"], [-3., 0.])
        self.assertEqual(delta["density"], [0., .5])
        final = c.changes(peaks, 2, old, old, step, step)
        self.assertEqual(final["pressure"], [0., 0.])
        self.assertEqual(peaks["pressure"], dict(step=1, i=1, signed=-1.5, value=1.5))
        self.assertIsNone(peaks["step_dq"]["i"])


if __name__ == "__main__":
    unittest.main()
