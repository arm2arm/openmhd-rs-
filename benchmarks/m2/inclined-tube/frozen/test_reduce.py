"""Adversarial and arithmetic checks on the paired trajectory reader."""
from io import BytesIO
import unittest

from reduce import frames, source_owner, stages, verify_prefix


def record(step, stage, on, local, shadow, raw, increment):
    return " ".join(map(str, (step, stage, "a"*64, on, 0, 0, local, 0, 0, shadow, 0, 0,
                              0, raw, increment, 1, 1, 0, 1e-14, 0)))


def sample():
    return [dict(step=0), dict(step=2, corrected=dict(energy=.875, axial=0.),
                               shadow=dict(energy=.5, axial=0.))]


class Reader(unittest.TestCase):
    def test_budget(self):
        # Both stages start at the old accepted field. Predictor increments
        # are intentionally different and must never enter the accepted sum.
        lines = [record(1, 0, 1.25, .75, .75, -.25, .5),
                 record(1, 1, 1., .875, .75, -.125, .125),
                 record(2, 0, 1.25, .75, .5, -.25, .5),
                 record(2, 1, .875, .75, .5, -.25, .125)]
        rows = sample()
        stages("\n".join(lines), 16, 1., rows)
        self.assertEqual(rows[-1]["sum_correction"], .25)
        self.assertEqual(rows[-1]["energy_gap"], .375)
        with self.assertRaisesRegex(ValueError, "transfer"):
            lines[-1] = record(2, 1, .875, .75, .5, -.25, .126)
            stages("\n".join(lines), 16, 1., sample())

    def test_damage(self):
        start = record(1, 0, 1., 1., 1., 0., 0.)
        with self.assertRaisesRegex(ValueError, "stage count"):
            stages(start, 16, 1., sample())
        with self.assertRaisesRegex(ValueError, "stage order"):
            stages("\n".join([start]*4), 16, 1., sample())
        with self.assertRaisesRegex(ValueError, "stage data"):
            stages("\n".join([start.replace("1e-14", "nan")]*4), 16, 1., sample())
        with self.assertRaisesRegex(ValueError, "short frame"):
            frames(BytesIO(b"PAIRED_TUBE_1 16\n" + bytes(10)), 16, [0])

    def test_alignment(self):
        self.assertEqual(source_owner(0, 16, 1), 15+16*15+16*16*30)
        self.assertEqual(source_owner(2+32*2+32*32*4, 32, 2), 0)
        self.assertEqual(source_owner(785, 16, 16), 785)
        pair = dict(short_stage_sha256="a"*64, frames=[1, 2])
        for bad in [dict(pair, frames=[1, 3]), dict(pair, short_stage_sha256="b"*64)]:
            with self.assertRaisesRegex(ValueError, "prefix"):
                verify_prefix(pair, bad)


if __name__ == "__main__":
    unittest.main()
