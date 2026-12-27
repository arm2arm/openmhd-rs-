"""Analytical checks of the material collision observer, without an evolution."""
import math
import unittest

import balance as b


class Balance(unittest.TestCase):
    def test_pressure(self):
        heat, h, mass, dt = .25, .125, .125, .0625
        for width in (h, h+1e-14, h-1e-14, .09375, .15625):
            p, ad, loss, extra, gain = b.pressure(heat, h, width, mass, dt)
            r = (width/h)**(1-b.GAMMA)
            self.assertAlmostEqual(heat+ad, r*heat, delta=1e-15)
            self.assertAlmostEqual(heat-p*(width-h), r*heat+extra, delta=1e-15)
            self.assertAlmostEqual(1+gain, (heat+ad+extra)/(r*heat), delta=1e-15)
            if width >= h:
                self.assertEqual((loss, extra, gain), (0., 0., 0.))
            else:
                self.assertGreater(extra, loss)
                self.assertGreater(gain, 0.)
        self.assertAlmostEqual(b.pressure(heat, h, h, mass, dt)[0], (b.GAMMA-1)*heat/h)
        with self.assertRaises(ValueError):
            b.pressure(heat, h, 0., mass, dt)

    def test_kinetic(self):
        for n in (64, 128, 256):
            cells = b.initial(n)
            self.assertEqual((cells[0][1], cells[n//2][1]), (0., 0.))
            values = b.state(cells)
            self.assertAlmostEqual(values["internal"], .9, delta=1e-14)
            self.assertAlmostEqual(values["kinetic"], 81/128-27/(16*n), delta=1e-14)
            self.assertEqual(values["momentum"], 0.)
            self.assertAlmostEqual(values["entropy"], 0., delta=1e-14)
            # Cell-mean kinetic energy omits the within-cell variance.
            mean = sum((u[1]+cells[i-1][1])**2/(8*n) for i, u in enumerate(cells))
            self.assertAlmostEqual(values["kinetic"]-mean, 4*(9/8)**2/(24*n), delta=1e-14)

    def test_analytic_pair(self):
        # Prescribe a midpoint velocity [0,u,0,-u]. It is a cyclic inertia
        # eigenvector with eigenvalue 2m/3. Obtain each endpoint directly
        # from the matching pressure jump and the chosen midpoint.
        m, dt, u, i0 = .25, 1/16, 1/8, .225
        change = dt*u
        stress, heat = [], []
        for dh in (change, -change, -change, change):
            r = (1+dh/m)**(-2/3)
            q = 2*m*u*u/(2*m+dh) if dh < 0 else 0.
            p = (1-r)*i0/dh+2*r*q/(1+r)
            stress.append(p)
            heat.append(i0-p*dh)
        dq = dt*(stress[0]-stress[1])/(2*m/3)
        shape = (0., 1., 0., -1.)
        old = [(i*m, sign*(u-dq/2), i0) for i, sign in enumerate(shape)]
        new = [(i*m+sign*change, sign*(u+dq/2), heat[i]) for i, sign in enumerate(shape)]
        result = b.pair(old, new, dt)
        self.assertAlmostEqual(result["heat"], 4*m*u*u*change/(2*m-change), delta=1e-15)
        self.assertGreater(result["excess_internal"], result["heat"])
        self.assertAlmostEqual(result["predicted_entropy_change"],
                               b.state(new)["entropy"]-b.state(old)["entropy"], delta=1e-14)
        self.assertAlmostEqual(b.state(old)["energy"], b.state(new)["energy"], delta=1e-14)
        self.assertLess(result["max_impulse"], 1e-14)
        x, v, e = new[1]
        for damaged in ((x+1e-5, v, e), (x, v+.01, e), (x, v, e+.01)):
            with self.assertRaises(ValueError):
                b.pair(old, [new[0], damaged, *new[2:]], dt)

    def test_reflection(self):
        original = b.initial(64)
        for i in (0, 1, 32, 63):
            for field in range(3):
                cells = list(original)
                row = list(cells[i])
                row[field] += 1e-5
                cells[i] = tuple(row)
                with self.assertRaises(ValueError):
                    b.state(cells)
        with self.assertRaises(ValueError):
            b.state([original[1], *original[1:]])

    def test_limits(self):
        valid = dict(zip(b.FIELDS, (32, 5e-13, .1, .2, 1e-11, 1e-11, 1e-14,
                                    1-1e-10, 1e-10, -1e-11, .75, .25, 0., 0.)))
        b.limits(valid, 1.)
        for k, v in (("iterations", 33), ("iterations", 0), ("delta", 6e-13),
                     ("min_width", 0.), ("min_pressure", -1.), ("max_drift", 2e-11),
                     ("max_impulse", 2e-11), ("max_work", 2e-14), ("min_ratio", 1-2e-10),
                     ("max_ratio_error", 2e-10), ("momentum", 2e-11),
                     ("kinetic", .75001), ("heat", -1.), ("entropy", math.nan)):
            with self.assertRaises(ValueError):
                b.limits(dict(valid, **{k: v}), 1.)

    def test_archive(self):
        # Valid framing with stationary synthetic cells. It must not be
        # accepted as the registered colliding initial state.
        rows = ["COLLISION_V1 64 16 1024"]
        for j in range(1025):
            if j:
                rows.append(f"STEP {j} 1 0 .015625 .6 0 0 0 1 0 0 0 .9 0 0")
            if j == 1 or j % 32 in (0, 31):
                rows.append(f"FRAME {j}")
                rows.extend(f"CELL {i} {i/64} 0 {.9/64}" for i in range(64))
        rows.append("END 1024")
        text = "\n".join(rows)+"\n"
        data, frames = b.records(text, 64, 16)
        self.assertEqual((len(data), len(frames)), (1024, 66))
        self.assertEqual(sum(j-1 in frames for j in frames), 33)
        with self.assertRaises(ValueError):
            b.read(text, 64, 16)
        for corrupt in (text.replace("FRAME 31\n", ""), text.replace("STEP 99 ", "STEP 98 "),
                        text.replace("STEP 2 1 ", "STEP 2 1.5 "), text.replace(".015625 ", "inf ", 1),
                        text.replace("CELL 6 ", "CELL 5 ", 1), text+"END 1024\n"):
            with self.assertRaises(ValueError):
                b.records(corrupt, 64, 16)


if __name__ == "__main__":
    unittest.main()
