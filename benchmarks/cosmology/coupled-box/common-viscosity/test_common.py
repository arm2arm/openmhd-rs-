"""Synthetic controls for check_common. No archived files or third-party modules."""

import math
import unittest

import check_common as c


def layers(deficit=1e-5, speeds=(0., 0.125, -0.125, 0.), boost=0.):
    states = []
    for i, velocity in enumerate(speeds):
        q = velocity+boost
        h = c.bound(0.25, 4) + (1e-5 if i else -deficit)
        states.append((0.25, 0.25*q, 0., 0., h+0.125*q*q))
    return states


def sample():
    before = layers()
    scales, planes, faces = c.project(before, "scaled")
    after = []
    for i, (m, j, y, z, energy) in enumerate(before):
        left, right = faces[i-1], faces[i]
        after.append((m, j+left[2]-right[2], y, z, energy+left[3]-right[3]))
    return dict(SCALE=scales, PLANE=planes, RIGHT=faces, BEFORE=before, AFTER=after)


class Common(unittest.TestCase):
    def test_common_root(self):
        for boost in (0., 0.25):
            u = layers(boost=boost)
            (s, used), planes, faces = c.project(u, "scaled")
            full, raw, edges = c.project(u, "full")
            self.assertEqual(full, (s, 1.))
            self.assertEqual(s, used)
            self.assertTrue(0 < s < 1)
            self.assertAlmostEqual(planes[0][6], 1e-5)
            self.assertAlmostEqual(faces[0][2], -s*4e-5/0.125)
            self.assertTrue(any(p[6] > p[2] for p in planes))
            self.assertLess(sum(p[6] for p in planes), sum(p[6] for p in raw))
            for p, face, full_face in zip(planes, faces, edges):
                self.assertGreaterEqual(p[6]+1e-16, p[2])
                self.assertAlmostEqual(face[3], s*full_face[3])
            # Independently bracket the first feasible scale by bisection.
            lo, hi = 0., 1.
            for _ in range(60):
                trial = (lo+hi)/2
                if all(trial*(p[7]-trial*p[8]) >= p[2] for p in raw):
                    hi = trial
                else:
                    lo = trial
            self.assertAlmostEqual(s, hi)
        # Equal and opposite jumps give B=0 even though positive heat is needed.
        pair, p, _ = c.project(layers(speeds=(0., 0.125, 0., -0.125)), "scaled")
        self.assertEqual(p[0][8], 0.)
        self.assertAlmostEqual(pair[0], 0.5)

    def test_zero_and_infeasible(self):
        flat = (0.,)*4
        result, planes, faces = c.project(layers(-1e-5, flat), "scaled")
        self.assertEqual(result, (0., 0.))
        self.assertTrue(all(not any(p[6:]) for p in planes))
        self.assertTrue(all(not any(f[1:]) for f in faces))
        for states in (layers(speeds=flat), layers(0.0003)):
            with self.assertRaises(ValueError):
                c.project(states, "scaled")

    def test_corrupt_exchange(self):
        c.exchange(sample(), "scaled")
        for tag, k in (("RIGHT", 1), ("RIGHT", 3), ("PLANE", 7), ("PLANE", 9),
                       ("AFTER", 0), ("AFTER", 1), ("AFTER", 4)):
            step = sample()
            damaged = list(step[tag][0])
            damaged[k] += 1e-6
            step[tag][0] = tuple(damaged)
            with self.assertRaises(ValueError):
                c.exchange(step, "scaled")
        with self.assertRaises(ValueError):
            c.exchange(sample(), "full")

    def test_corrupt_history(self):
        lines = [f"C2_COMMON_VISCOSITY_V1 drift full 8 384 {c.K0}"]
        for j in (1, 2):
            lines.append(f"STEP {j} " + " ".join(map(str, c.factors(j, 384))))
            for tag in "START FIELD0 OPEN FLUX BEFORE AFTER SCALE PLANE RIGHT FIELD1 KICK FINAL".split():
                if tag == "SCALE":
                    lines.append("SCALE 0 1")
                else:
                    size = {"FIELD0": 8, "FIELD1": 8, "PLANE": 10, "RIGHT": 4}.get(tag, 5)
                    lines.extend(f"{tag} {i}" + " 0"*size for i in range(8))
            lines.append(f"DONE {j}")
        text = "\n".join(lines + ["END 2"])
        self.assertEqual(len(c.parse(text, "drift", "full", 8, 384)), 2)
        for a, b in (("END 2", "END 1"), ("OPEN 0", "OPEN 1"), ("SCALE 0", "SCALE nan"),
                     ("FINAL 0 0", "FINAL 0 1"), ("DONE 1", "DONE 2"), ("STEP 2", "STEP 3")):
            with self.assertRaises(ValueError):
                c.parse(text.replace(a, b, 1), "drift", "full", 8, 384)

    def test_layer_identities(self):
        for n in (8, 16, 32):
            h = 1/n
            for x in (0., 0.057, 0.167, 0.26, 0.49):
                for k in (1, 2):
                    p, g = c.kernel(x, n, k)
                    self.assertAlmostEqual(c.kernel(1-x, n, k)[0], p, places=12)
                    self.assertAlmostEqual(c.kernel(1-x, n, k)[1], -g, places=12)
                    left, right = [c.kernel(x+dx, n, k-1)[0] for dx in (-h/2, h/2)]
                    self.assertAlmostEqual(g, (left-right)/h, places=11)
            # A complete set of adjacent sources represents a uniform layer.
            for k in (1, 2):
                values = [c.kernel((i+0.31)/n, n, k) for i in range(n)]
                for col in zip(*values):
                    self.assertLess(abs(math.fsum(col)/n), 1e-12)


if __name__ == "__main__":
    unittest.main()
