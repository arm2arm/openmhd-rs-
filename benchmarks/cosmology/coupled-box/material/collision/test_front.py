"""Analytic snapshots for the front reader, without an evolution or archive."""
import math
import unittest

import front


N = 64


def layers(k):
    """Put k compressed layers on each side. Absorb the missing length at the seam."""
    # The first upstream layer shares one motionless node with the compressed gas.
    x = [0.]*N
    for j in range(1, N//2):
        offset = (min(j, k)*7/16+max(0, j-k))/N
        x[N//2+j], x[N//2-j] = .5+offset, .5-offset
    x[N//2] = .5
    rows = []
    for i, (l, r) in enumerate(zip(x, x[1:]+[1.])):
        v = 0. if i == 0 or abs(i-N//2) <= k else (9/8 if i < N//2 else -9/8)
        pressure = 57/20 if N//2-k <= i < N//2+k else 3/5
        rows.append((l, v, pressure*(r-l)*1.5))
    return rows


class Front(unittest.TestCase):
    def test_mach_two(self):
        gas = front.cells(N, layers(16))
        for sign, x in ((-1, 25/64), (1, 39/64)):
            result = front.candidate(gas, sign, 1/8)
            self.assertEqual(result["reason"], "possible")
            self.assertEqual(result["x"], x)
            self.assertEqual(result["face"], 32+sign*16)
            self.assertEqual(result["outward_error"], 0.)
            self.assertEqual(result["flanks"]["upstream"]["q"], [-9/8, -9/8])
            self.assertAlmostEqual(result["predicted_density_ratio"][0], 16/7)
            self.assertAlmostEqual(result["predicted_velocity_jump_squared"][1], (9/8)**2)

    def test_jump_conditions(self):
        def gas(rho, p, q):
            return rho, p, p/rho**(5/3), q

        up = gas(1., 3/5, -9/8)
        down = gas(16/7, 57/20, 0.)
        bad = front.jump([gas(16/7, 57/20, -.25)]*2, [up]*2)
        self.assertEqual(bad["reason"], "incompatible_jump")
        self.assertTrue(bad["density_ok"])
        self.assertFalse(bad["velocity_ok"])
        bad = front.jump([gas(2., 57/20, math.sqrt(9/8)-9/8)]*2, [up]*2)
        self.assertFalse(bad["density_ok"])
        self.assertTrue(bad["velocity_ok"])
        self.assertEqual(front.jump([up, down], [up]*2)["reason"], "no_separated_flanks")
        cold = (2., (3/5)*2**(5/3), up[2], 0.)
        self.assertEqual(front.jump([cold]*2, [up]*2)["reason"], "no_separated_flanks")

    def test_missing_support(self):
        gas = front.cells(N, layers(0))
        self.assertEqual(front.candidate(gas, -1, 1/8)["reason"], "no_drop")
        self.assertEqual(front.candidate(front.cells(N, layers(2)), 1, 1/8)["reason"],
                         "insufficient_cells")
        # A tie must retain the first drop, even if a later one has room for flanks.
        for i in range(32, 38):
            gas[i] = gas[i]._replace(p=4. if i < 34 else 2.)
        for i in range(38, N):
            gas[i] = gas[i]._replace(p=1.)
        self.assertEqual(front.candidate(gas, 1, 1/8)["face_from_centre"], 2)

    def test_moving_speed(self):
        frames = {4*i: layers(i//2) for i in range(33)}
        result = front.measure(N, 128, frames)
        self.assertEqual(len(result["track"]), 32)
        self.assertEqual(result["simultaneous_steps"], list(range(24, 129, 4)))
        for name, sign in front.SIDES:
            self.assertEqual(result["speed"][name], dict(signed=sign*7/8, outward=7/8, error=0.))
            self.assertEqual(result["counts"][name]["insufficient_cells"], 4)
        frames[96] = layers(0)
        self.assertIsNone(front.measure(N, 128, frames)["speed"]["left"]["signed"])
        frames[96] = layers(2)
        # Displacement of an unsupported candidate is still reported.
        changed = front.measure(N, 128, frames)["speed"]["right"]
        self.assertAlmostEqual(changed["outward"], 14*(7/16)/N*32)
        self.assertGreater(changed["error"], 0.)

    def test_integrated_error(self):
        # Both fronts cut through cells. Alternating endpoint velocities have zero mean.
        gas = front.cells(8, [(i/8, (-1.)**i, .9/8) for i in range(8)])
        l1 = front.integrated_error(gas)
        self.assertAlmostEqual(l1["rho"], 9/32)
        self.assertAlmostEqual(l1["p"], 63/128)
        self.assertAlmostEqual(l1["q"], 45/256)
        matched = front.integrated_error(front.cells(N, layers(16)))
        self.assertAlmostEqual(matched["rho"], 0.)
        self.assertAlmostEqual(matched["p"], 0.)
        self.assertAlmostEqual(matched["q"], 2*(9/16)/N)

    def test_front_inventory(self):
        frames = {i: layers(0) for i in range(33)}
        for damaged in (layers(0)[:-1], [layers(0)[0]]*N,
                        [(0., math.nan, 1.)]+layers(0)[1:], [(0., 0., 0.)]+layers(0)[1:]):
            with self.assertRaises(ValueError):
                front.measure(N, 32, {**frames, 24: damaged})
        with self.assertRaises(ValueError):
            front.measure(N, 32, {**frames, 0: layers(1)})
        del frames[15]
        with self.assertRaises(ValueError):
            front.measure(N, 32, frames)


if __name__ == "__main__":
    unittest.main()
