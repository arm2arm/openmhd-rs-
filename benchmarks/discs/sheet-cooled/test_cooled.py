"""Small independent controls for the frozen cooled-wave reduction."""

import math
import unittest
from hashlib import sha256

import check as c


class CooledTests(unittest.TestCase):
    def test_laminar_split(self):
        for gamma in c.GAMMAS.values():
            for fixed in (True, False):
                dt = 1/128
                p = c.background(gamma, 0, dt, fixed)
                half = math.exp(-dt/40)
                cooling = 0.
                for _ in range(128):
                    inner = p*half + (gamma-1)*0.001*1.5**2*dt
                    cooling += (1-half)*(p+inner)/(gamma-1)
                    p = inner*half
                state = c.null_state(gamma, 1, fixed)
                self.assertAlmostEqual(p, state["pressure"], places=12)
                self.assertAlmostEqual(cooling, state["cooled"], places=12)
                if fixed:
                    self.assertAlmostEqual(state["alpha"] * c.factor(dt),
                                           4/(9*gamma*(gamma-1)*20), places=13)

    def test_flux_jacobian(self):
        # Differentiate the nonlinear primitive equations at a point with
        # neither sine nor cosine zero. Keep the full lab shear in stress.
        k = math.pi/2
        s, a = math.sin(0.7), math.cos(0.7)
        state = (0.6, -0.12, 0.27, 0.08)
        for gamma in c.GAMMAS.values():
            def primitive(e):
                d, u, v, p = [e*x for x in state]
                rho, pressure = 1+d*a, c.background(gamma, 2)+p*a
                rx, px, ux, vy = -k*d*s, -k*p*s, k*u*a, k*v*a-1.5
                txx = (-k*k*p*a/rho + pressure*k*k*d*a/rho**2
                       - 2*px*rx/rho**2 + 2*pressure*rx*rx/rho**3)
                heat = 0.001*rho*(4*ux*ux/3 + vy**2)
                return (-u*s*rx-rho*ux,
                        -u*s*ux + 2*v*s - px/rho - 2*math.pi*0.2*d*s
                        + 4*0.001/3*(rx*ux/rho-k*k*u*s),
                        -u*s*vy - 2*u*s + 0.001*(rx*vy/rho-k*k*v*s),
                        -u*s*px - gamma*pressure*ux - pressure/20
                        + (gamma-1)*(heat + 0.06*txx))

            h = 1e-5
            for x, y, basis, rate in zip(primitive(h), primitive(-h), (a, s, s, a),
                                         c.rhs(2, state, gamma)):
                self.assertAlmostEqual((x-y)/(2*h*basis), rate, places=9)

    def test_reference_refinement_and_onset(self):
        for gamma in c.GAMMAS.values():
            rows = c.reference(gamma)
            self.assertEqual(len(rows), 97)
            self.assertAlmostEqual(rows[0][5], 1/math.pi)
            self.assertLess(rows[1][0], 1)
            self.assertGreater(rows[-1][0], 1)
            self.assertGreater(c.omega2(gamma, 0), 0)
            self.assertLess(c.omega2(gamma, 6), 0)

    def test_rejects_corruption(self):
        binary = "a"*64
        raw = b"abc"
        job = dict(args=["timeout", "900", "./solver", "g2", "32", "fixed"],
                   inputs={"solver": binary}, cpu=1, threads=1, memory="2Gi",
                   return_code=0, archived_sha256=sha256(raw).hexdigest(),
                   trailing_lfs_removed=1, output_sha256=sha256(raw+b"\n").hexdigest())
        c.receipt(raw, job, binary, "g2", 32, "fixed")
        for bad in (dict(job, return_code=1), dict(job, inputs={"solver": "x"}),
                    dict(job, trailing_lfs_removed=0)):
            with self.assertRaises(ValueError):
                c.receipt(raw, bad, binary, "g2", 32, "fixed")
        with self.assertRaises(ValueError):
            c.numbers("CELL 1 0 0 0 nan", "CELL", 5)
        rows = [dict(t=i/16, magnetic=0., maxwell=0., mean_b=0., centred=0., face=0.,
                     budget=0., net_gravity=0., gravity_balance=0.,
                     **c.null_state(2., i/16, True)) for i in range(17)]
        self.assertTrue(c.inspect(rows, 2., "fixed")["passed"])
        rows[6]["reynolds"] = 0.01
        self.assertFalse(c.inspect(rows, 2., "fixed")["passed"])


if __name__ == "__main__":
    unittest.main()
