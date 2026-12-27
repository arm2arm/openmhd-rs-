"""Synthetic preflight for the complete signed lane reader. No solver required."""

import math
import unittest

import check_lanes as check


SHA = "f" * 64


def packet(name, n, wrong=False):
    """Translate linear profiles by characteristics, then sum native rows.

    Compensate the outermost bin at each end for net mass changes of the
    unbounded solution. These synthetic caps test inventory only.
    """
    delta, speed = {"positive": (-.0045, .2), "reversal": (.0045, .2), "null": (0., 0.)}[name]
    v = (24 / 61)**2 * 3 / n
    side = 4 if n == 61 else 8
    lines = [f"LANES_V1 {name} {n} {SHA}"]
    for j in range(5):
        t = 0.1 * j
        lines.append(f"FRAME {j} {t} {j * 10} 0 {0.01 if j else 0}")
        bins = [[0.] * 5 for _ in range(61)]
        for plane in range(n):
            z = (plane + .5) * 6 / n - 3
            for sign in (-1, 1):
                start = -.04 + sign * speed
                w = start * math.exp(-4 * t)
                shift = (start - w) / 4
                ratio = 1 + .2 * (z - shift) + sign * delta
                if plane * 61 // n in (0, 60):
                    ratio += .2 * shift * 61 / 2
                if wrong and j == 4:
                    w = -.08 * math.exp(-4 * t) - w
                dust = v * 1e-7 * ratio
                values = [v, v, dust, v * w, dust * w]
                lines.append(f"LANE {plane} {sign} {side * side // 2} " + " ".join(map(str, values)))
                cell = bins[plane * 61 // n]
                for k, value in enumerate(values):
                    cell[k] += value
        lines.append("step\ttime\tbin\tz\tvolume\tgas_mass\tdust_mass\tvolume_w\tdust_w")
        for i, row in enumerate(bins):
            lines.append("\t".join(map(str, [j, t, i, (i - 30) * 6 / 61, *row])))
    return "\n".join(lines + ["COMPLETE 4"])


class Lanes(unittest.TestCase):
    def test_signed_clock(self):
        for name, expected in (("positive", .0045), ("reversal", -.0045), ("null", 0.)):
            start = check.solution(name, 0)
            self.assertAlmostEqual(start["Dz"], expected)
            self.assertAlmostEqual(start["w"], -.04)
            self.assertAlmostEqual(start["K"], 2e-8, delta=1e-21)
        turn = -math.log(.55) / 4
        self.assertAlmostEqual(check.solution("reversal", turn)["Dz"], 0.)
        self.assertLess(check.solution("reversal", .1)["Dz"], 0)
        self.assertGreater(check.solution("reversal", .2)["Dz"], 0)

    def test_pooled_moments(self):
        a = dict(C=1., K=1., Dz=-1., w=2.)
        b = dict(C=-4., K=2., Dz=2., w=-2.)
        means = check.pooled([(1., a), (3., b)])
        self.assertEqual(means["Dz"], 1.25)
        self.assertEqual(means["w"], -1.)
        self.assertAlmostEqual(means["minus_mean_C_over_mean_K"], 11 / 7)
        b.update(K=0., Dz=None)
        mixed = check.pooled([(1., a), (3., b)])
        self.assertIsNone(mixed["Dz"])
        self.assertEqual(mixed["minus_mean_C_over_mean_K"], 11.)

    def test_exact_packet(self):
        for name in ("positive", "reversal", "null"):
            for n in (61, 122):
                with self.subTest(name=name, n=n):
                    result = check.analyze(packet(name, n), name, n, SHA)
                    self.assertTrue(result["passed"], result["checks"])
                    self.assertLess(result["dynamic_Dz_rms"], 1e-12)
                    self.assertAlmostEqual(result["measured"]["Dz"], result["reference"]["Dz"])
                    self.assertEqual(len(result["frames"]), 5)

    def test_damaged_packet(self):
        original = packet("reversal", 61)
        lines = original.splitlines()
        # Perturb one native flux after the seed without altering observer output.
        second = lines.index(next(row for row in lines if row.startswith("FRAME 1 ")))
        lines[second + 1] = lines[second + 1].rsplit(" ", 1)[0] + " 0.0"
        for damaged in (original.replace(SHA, "a" * 64), original[:-2], "\n".join(lines),
                        original.replace("LANE 0 -1 ", "LANE 0 1 ", 1)):
            with self.assertRaises(ValueError):
                check.analyze(damaged, "reversal", 61, SHA)
        # Internally consistent data with reversed late covariance must survive
        # parsing, fail the physics gates, and preserve the failed measurement.
        result = check.analyze(packet("reversal", 61, wrong=True), "reversal", 61, SHA)
        self.assertFalse(result["passed"])
        self.assertEqual(result["wrong_sign"], 21)
        self.assertLess(result["frames"][-1]["measured"]["Dz"], 0.)


if __name__ == "__main__":
    unittest.main()
