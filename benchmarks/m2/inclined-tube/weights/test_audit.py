"""Arithmetic, alignment and damage controls for the sweep reader."""
import unittest

from audit import frame_hashes, prefixes, score, solves, stages


def record(j, face="a", shadow=".875"):
    # The reference transitions from 1 to 0.75 to 1.0 at both stages.
    return (f"1 {j} " + face*64 +
            f" 1 0 0 .75 0 0 {shadow} 0 0 0 -.25 .25 1 1 0 1e-14 0\n").encode()


class Reader(unittest.TestCase):
    def test_solves(self):
        data = (b"TUBE_WEIGHT_1 one 1.0\n1 0 1 .5 1 1e-13 2\n"
                b"1 1 4 .3 2 0 0\n")
        row = solves(data, 16, 1, "one")
        self.assertEqual(row["min_norm"], [1., .3])
        self.assertEqual(row["iterations"], 2)
        for k, v in [(b"one 1.0", b"one 8"), (b".5", b"0"), (b".5", b"nan"),
                     (b"1e-13", b"1e-7"), (b"1 0", b"1 1")]:
            with self.assertRaises(ValueError):
                solves(data.replace(k, v), 16, 1, "one")

    def test_history(self):
        initial = dict(step=0)
        sample = dict(step=1, corrected=dict(energy=1., axial=0.),
                      shadow=dict(energy=.875, axial=0.))
        rows = [initial, sample]
        data = record(0)+record(1)
        key = stages(data, 1., rows, False)["reference_sha256"]
        self.assertEqual(key, stages(record(0, shadow=".75")+record(1),
                                     1., rows, False)["reference_sha256"])
        self.assertNotEqual(key, stages(record(0, "b")+record(1),
                                        1., rows, False)["reference_sha256"])
        for bad in (b"", data[:-40], data.replace(b"-.25", b"-.2"), data+record(0)):
            with self.assertRaises(ValueError):
                stages(bad, 1., rows, False)
        with self.assertRaisesRegex(ValueError, "identity"):
            stages(data, 1., rows, True)
        sample = b"HEADER\n"+bytes(8+2*208)
        changed = sample[:-1]+b"x"
        self.assertEqual(frame_hashes(sample, 1, [0], True),
                         frame_hashes(sample, 1, [0], False))
        with self.assertRaisesRegex(ValueError, "identity frame"):
            frame_hashes(changed, 1, [0], True)
        ref = dict(frames=[0, 1], stage_prefix="a", solve_prefix="b")
        with self.assertRaisesRegex(ValueError, "different short prefix"):
            prefixes(dict(weights=dict(one=ref)), dict(weights=dict(one=dict(ref, solve_prefix="c"))))

    def test_scoring(self):
        p = dict(lower=.8, estimate=.85, upper=.9)
        ref = [dict(t=.5, energy=.7, axial=.8, published=dict(energy=p, axial=p)),
               dict(t=1, energy=.4, axial=.6, published=dict(axial=p))]
        rows = [dict(t=.5, energy=.8, axial=.8), dict(t=1, energy=.85, axial=.7)]
        self.assertEqual(score(ref, rows), [(True, True), (False, True), (True, False)])
        with self.assertRaisesRegex(ValueError, "time mismatch"):
            score(ref, rows[::-1])
