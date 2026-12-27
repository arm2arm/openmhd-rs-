"""Synthetic controls for the torque reader. Run each method in its own workflow."""
from io import BytesIO
import unittest

import torque as t


def words(tag="star_l", w=1., adv=(0., 2., 0.), gas=(1., 0., 0.), mag=t.ZERO,
          tension=t.ZERO, jump=t.ZERO):
    return [tag, *map(str, (w, *adv, *gas, *mag, *tension, *jump))]


def sample(row, expected=(1., 2., 0.), *, axis=0, sign=1., guide=True):
    return t.sample(row, expected, axis, sign, guide)


def channel(grid, text, mixed, seed="guide"):
    header = f"TORQUE_V1 kinetic {seed} plus {grid.n} {grid.steps} {grid.dt} {t.EPS}\n"
    return t.Coupled(BytesIO(text.encode()), BytesIO((header+mixed).encode()), seed, "plus", grid)


class Torque(unittest.TestCase):
    def test_clocks_and_lifts(self):
        for n in (8, 16):
            for steps in (32, 64):
                g = t.experiment("zero", "minus", n, steps)
                self.assertEqual(g.dt*steps, 1/8)
                self.assertEqual(len(g.regions["core"]), (n//4)**3)
        self.assertRaises(ValueError, t.experiment, "guide", "plus", 16, 16)
        g = t.experiment("guide", "plus", 8, 32)
        self.assertEqual(t.geometry(g, (0, 7, -1, 0, 0)), (0, -1, {}))
        self.assertRaises(ValueError, t.geometry, g, (0, 7, 0, 0, 0))
        sample(words(gas=(-1, 0, 0), mag=(-.5, 0, 0), tension=(1, 0, 0)),
               (-.5, 2, 0), sign=-1)

    def test_wave_selection(self):
        for tag in t.FAN:
            sample(words(tag))
            self.assertRaises(ValueError, sample, words(tag, .75))
            sample(words("blend_"+tag, .25))
            for w in (0., 1.):
                self.assertRaises(ValueError, sample, words("blend_"+tag, w))
        for w in (0., .25, 1.):
            for name in ("upwind_l", "upwind_r"):
                sample(words(name, w))
        for name, w in (("bad", 1.), ("fallback", 0.), ("hll", 1.), ("upwind_l", 1.1)):
            self.assertRaises(ValueError, sample, words(name, w))

    def test_hll_jump(self):
        for branch, w in (("hll", 0.), ("fallback", .7), ("fallback", 1.), ("blend_star_r", .2)):
            sample(words(branch, w, jump=(0, 0, -2)), (1, 2, -2))
            sample(words(branch, w))
        for name in t.PURE:
            self.assertRaises(ValueError, sample, words(name, jump=(0, 0, -2)), (1, 2, -2))

    def test_field_stress(self):
        # A normal field of 1 and two transverse fields ±1 averaged equally.
        mixed = dict(mag=(1, 0, 0), tension=(-1, 0, 0))
        sample(words("hll", 0., **mixed))
        self.assertRaises(ValueError, sample, words(**mixed))
        sample(words(mag=(1, 0, 0), tension=(-1, -1, 0)), (1, 1, 0))
        self.assertRaises(ValueError, sample, words(mag=(1, 0, 0), tension=(-1, -2, 0)), (1, 0, 0))
        self.assertRaises(ValueError, sample, words(mag=(-1, 0, 0), tension=(1, 0, 0)))
        self.assertRaises(ValueError, sample, words(gas=(1, -1, 0), mag=(0, 1, 0)))
        self.assertRaises(ValueError, sample, words("hll", 0., **mixed), guide=False)
        self.assertRaises(ValueError, sample, words("double_r"), guide=False)
        sample(words(), guide=False)

    def test_rate_and_finiteness(self):
        self.assertRaises(ValueError, sample, words()[:-1])
        self.assertRaises(ValueError, sample, words(w=float("nan")))
        self.assertRaises(ValueError, sample, words(adv=(float("inf"), 0., 0.)))
        self.assertRaises(ValueError, sample, words(), (1., 2., 2.e-12))
        sample(words(), (1., 2., 5.e-13))

    def test_weight_stencil(self):
        faces = [(0, 1), (1, 2), (2, 3)]
        t.check_weights(faces, [.2, .2, .7], 4)
        self.assertRaises(ValueError, t.check_weights, faces, [.7, .2, .7], 4)
        self.assertRaises(ValueError, t.check_weights, faces, [.7], 4)

    def test_boundary_and_internal_arms(self):
        g = t.experiment("guide", "plus", 8, 32)
        i = min(g.regions["core"])
        stage = t.Stage()
        for lo in (i-1, i, i+1):
            geom = t.geometry(g, (lo, lo+1, 0, 0, 0))
            stage.face(words(), (1., 2., 0.), geom, True, 1.)
        self.assertEqual(stage.sums["side"]["advection"], [-1/8, -1/8])
        self.assertEqual(stage.sums["arm"]["advection"], [1/16, 1/8, 1/16])
        self.assertEqual(stage.sums["arm"]["gas_pressure"], [0., 0., 0.])
        self.assertEqual(stage.sums["side"]["gas_pressure"], [1/32, -1/32])
        geom = t.geometry(g, (i-64, i, 0, 0, 0))
        stage.face(words(gas=(0, 0, 1)), (0, 2, 1), geom, True, 1.)
        self.assertEqual(stage.sums["polar"]["advection"], [-1/16])
        self.assertEqual(stage.sums["arm"]["advection"][-1], 0.)

    def test_stage_order(self):
        g = t.experiment("guide", "plus", 8, 32)
        key = "F 0 1 0 0 0 "
        text = "STEP 1\n"+key+"0 1 2 0 0 0 1 3 0 0 0 0 0 0 0 0\n"
        old, predictor = words(), words(adv=(0., 3., 0.))
        def pair(a, b, label=key):
            return "STEP 1\n"+label+" ".join(a+b)+"\n"
        for mixed in (pair(old, predictor), pair(predictor, old), pair(old, predictor, "F 0 2 0 0 0 "),
                      pair(old, predictor)[:-1], pair(old, predictor[:-1])):
            reader = channel(g, text, mixed)
            reader.readline()
            if mixed == pair(old, predictor):
                reader.readline()
                self.assertEqual(reader.weights, [[1.], [1.]])
            else:
                self.assertRaises(ValueError, reader.readline)

    def test_trailer_and_clock(self):
        g = t.experiment("guide", "plus", 8, 32)
        self.assertRaises(ValueError, t.Coupled, BytesIO(), BytesIO(
            b"TORQUE_V1 kinetic guide plus 8 32 0.5 0.0625\n"), "guide", "plus", g)
        for trailer in ("END 32\nextra", "END 32", "END 31\n"):
            r = channel(g, "END 32\n", trailer)
            r.step = 32
            self.assertRaises(ValueError, r.readline)
        r = channel(g, "STEP 1\n", "STEP 2\n")
        self.assertRaises(ValueError, r.readline)

    def test_marker_delimiters(self):
        g = t.experiment("guide", "plus", 8, 32)
        for marker in (" END 32", "END\t32", "FRAME\t1 0", " STEP 1", " F 1", " C 1", ""):
            r = channel(g, marker+"\n", "END 32\nextra")
            self.assertRaisesRegex(ValueError, "surface marker", r.readline)
            self.assertRaisesRegex(ValueError, "unverified torque trailer", r.result, {})
        r = channel(g, "END 32\n", "END 32\n")
        r.step = 32
        self.assertEqual(r.readline(), "END 32\n")
        self.assertTrue(r.complete)

    def test_gravity_kicks(self):
        g = t.experiment("guide", "plus", 8, 32)
        i = min(g.regions["core"])
        row = f"C {i} 0 0 0 0 2 0 0 0 0 0 0 0 0 3 0\n"
        stream = channel(g, "FRAME 0 0\n"+row, "")
        stream.readline()
        stream.readline()
        self.assertEqual(stream.kicks, {"opening": [-3*g.dt/16], "closing": []})

    def test_signed_balance(self):
        def state(m, z):
            return dict(mass=m, specific_lz=z/m, lz=z, angular=[0, 0, z], conserved=[m])
        core = dict(initial=state(2, -4), final=state(4, -10),
                    body=[0], surface=[2], inward=[3], outward=[1],
                    face_torque=[0, 0, -3], arm_torque=[0, 0, -1], body_torque=[0, 0, -2])
        stages = {s: dict(integrated={k: dict.fromkeys(t.TERMS, 0.) for k in t.PARTS}) for s in t.STAGES}
        stages["old"]["integrated"]["polar"]["tension"] = -3.
        stages["predictor"]["integrated"]["arm"]["advection"] = -1.
        kicks = dict(opening=-1., closing=-1.)
        r = t.reconcile(stages, kicks, core)
        self.assertEqual(r["terms"]["mass"], -.5)
        self.assertEqual(r["terms"]["tension"], 3/8)
        self.assertEqual(r["measured"], .25)
        stages["old"]["integrated"]["polar"]["tension"] += .25
        stages["predictor"]["integrated"]["arm"]["advection"] -= .25
        self.assertRaises(ValueError, t.reconcile, stages, kicks, core)


if __name__ == "__main__":
    unittest.main()
