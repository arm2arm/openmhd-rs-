"""Synthetic controls for material heating, DM timing and the moving jump screen."""
import math
import unittest

import profiles as p
from profiles import front, m


def frames(clock=192, end=128, n=16):
    mass, pressure = m.GAS/n, m.K0*m.GAS**m.GAMMA
    gas = [m.Gas(i/n, 0., 1/n, mass, m.GAS, pressure, m.K0, pressure/(n*(m.GAMMA-1)),
                 0., 0., 0., 0., 0.) for i in range(n)]
    dm = [m.Point(i/n, 0., m.DM/n, 0., 0.) for i in range(n)]
    return [m.State(m.A0*2.5**(j/clock), 0., 0., 0., 0., 0., 0., gas, dm)
            for j in range(end*clock//192+1)]


def shock():
    """Each compressed interval has width 1/32 and each outer interval 3/32."""
    cells, x = [], 0.
    for i in range(16):
        inner = 4 <= i < 12
        h = (1 if inner else 3)/32
        rho, pressure = (16/7, 57/20) if inner else (1., 3/5)
        q = 0. if inner else (9/8 if i < 8 else -9/8)
        cells.append(front.Cell(x, x+h, rho, pressure, pressure/rho**m.GAMMA, q))
        x += h
    return cells


class Profiles(unittest.TestCase):
    def test_heating(self):
        masses = [m.GAS*w for w in (1/8, 3/8, 1/4, 1/4)]
        h = (1/8, 1/8, 1/4, 1/2)
        cells, x = [], 0.
        for mass, width, ratio in zip(masses, h, (2., .5, 1., 1.)):
            rho, k = mass/width, ratio*m.K0
            cells.append(front.Cell(x, x+width, rho, k*rho**m.GAMMA, k, 0.))
            x += width
        result = p.statistics(cells, masses)
        self.assertAlmostEqual(result["mean_log_k"], -math.log(2)/4)
        self.assertAlmostEqual(result["log_k_integral"], -m.GAS*math.log(2)/4)
        self.assertAlmostEqual(result["positive"], math.log(2)/8)
        self.assertAlmostEqual(result["negative"], -3*math.log(2)/8)
        self.assertAlmostEqual(result["below_mass"], 3/8)
        self.assertAlmostEqual(result["central_k"], .75)
        self.assertAlmostEqual(result["minimum_k"], .5)
        self.assertAlmostEqual(result["peak"], 3.)
        ratio = sum(u.p*w for u, w in zip(cells, h))/(m.K0*sum(u.rho**m.GAMMA*w for u, w in zip(cells, h)))
        self.assertAlmostEqual(result["thermal_ratio"], ratio)

    def test_reversal(self):
        states = frames()
        for j in (104, 105, 107):
            dm = list(states[j].dm)
            gap = {104: .03, 105: -.01, 107: -.1}[j]
            dm[9] = dm[9]._replace(x=dm[7].x+gap)
            states[j] = states[j]._replace(dm=dm)
        result = p.measure(states, 16, 192, 128)
        self.assertEqual(result["pre_reversal"]["step"], 104)
        self.assertAlmostEqual(result["reversal_a"], .25*states[104].a+.75*states[105].a)
        self.assertAlmostEqual(p.timing([.25, .36, .44], [.1, 0., -.2])[1], .36)
        self.assertEqual(result["pre_fold"]["step"], 98)

    def test_moving_flanks(self):
        for sign in (-1, 1):
            result = p.candidate(shock(), sign)
            self.assertEqual(result["reason"], "possible")
            self.assertEqual(result["x"], .5+sign/8)
            self.assertEqual(result["face"], 8+sign*4)
            self.assertEqual(result["flanks"]["upstream"]["q"], [-9/8, -9/8])
            self.assertNotIn("expected_x", result)
        gas = [u._replace(q=u.q/2) for u in shock()]
        self.assertEqual(p.candidate(gas, 1)["reason"], "incompatible_jump")
        gas = [u._replace(q=0.) for u in shock()]
        self.assertEqual(p.candidate(gas, -1)["reason"], "no_separated_flanks")

    def test_missing_support(self):
        gas = [u._replace(p=1.) for u in shock()]
        self.assertEqual(p.candidate(gas, 1)["reason"], "no_drop")
        gas[8] = gas[8]._replace(p=2.)
        gas[12] = gas[12]._replace(p=2.)
        result = p.candidate(gas, 1)
        self.assertEqual(result["reason"], "insufficient_cells")
        self.assertEqual(result["face"], 9)

    def test_epochs(self):
        for clock in (192, 384):
            for end in (98, 128, 192):
                result = p.measure(frames(clock, end), 16, clock, end)
                screen = result["screen"]
                count = (end-98)*clock//192
                self.assertEqual(result["pre_fold"]["step"], 98*clock//192)
                self.assertEqual(screen["frames"], count)
                self.assertEqual(len(screen["track"]), count)
                self.assertEqual(screen["counts"]["right"].get("no_drop", 0), count)
                self.assertEqual(screen["simultaneous_steps"], [])
                self.assertEqual(screen["last"] is None, end == 98)
                self.assertIsNone(result["reversal_a"])
                self.assertIsNone(result["pre_reversal"])

    def test_invalid_profiles(self):
        states = frames()
        with self.assertRaises(ValueError):
            p.measure(states[:-1], 16, 192, 128)
        with self.assertRaises(ValueError):
            p.measure([states[1], *states[1:]], 16, 192, 128)
        for replacement in (dict(x=1/16), dict(m=0.), dict(p=-1.), dict(q=math.nan)):
            gas = list(states[0].gas)
            gas[2] = gas[2]._replace(**replacement)
            with self.assertRaises(ValueError):
                p.measure([states[0]._replace(gas=gas), *states[1:]], 16, 192, 128)


if __name__ == "__main__":
    unittest.main()
