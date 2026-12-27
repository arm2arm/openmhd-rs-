"""Synthetic cadence controls without archived inputs or numerical evolution."""
import math
import unittest

import cadence as c


def state(i=0, **updates):
    r = dict.fromkeys(c.o.COLUMNS, 0.)
    r.update(t=i/64, steps=i*4, density=1., rho_min=.8, rho_max=1.2, pressure=1., p_min=.9,
             p_max=1.1, q=1., reynolds=1/30, alpha=1/90, cooled=i/1280, variance=.02, variance_y=.01)
    r.update(updates)
    return r


def record(tag, row):
    return tag+" "+" ".join(str(row[k]) for k in c.o.COLUMNS)+"\n"


class Cadence(unittest.TestCase):
    def test_thermal_source(self):
        gamma, dt = 5/3, 1/256
        start = c.thermal("THERM 0 0 1 .9 1.1 0", 0, 0., None, gamma)
        loss = (-math.expm1(-dt/40)+1.2*math.expm1(dt/40))/(gamma-1)
        line = f"THERM 1 {dt} 1.2 1 1.3 {loss}"
        end = c.thermal(line, 1, dt, start, gamma)
        self.assertAlmostEqual(end["error"], 0.)
        for bad in (line.replace("1.2 ", "1.4 "), line.replace("THERM 1 ", "THERM 2 "),
                    line.replace(str(dt), str(dt/2)), line.replace(str(loss), "0"),
                    line.replace(str(loss), str(loss+2e-12))):
            with self.assertRaises(ValueError):
                c.thermal(bad, 1, dt, start, gamma)

    def test_fine_samples(self):
        old = state()
        row = state(1, blend_peak=.25, blend_work=.25/64)
        self.assertEqual(c.fine_sample(record("FINE", row), 1, row, old, 2.)[0], row)
        for changes in (dict(steps=5), dict(blend_work=.25/32), dict(magnetic=1.),
                        dict(budget=1e-10), dict(p_min=.9+2e-11), dict(cooled=row["cooled"]+1e-16)):
            with self.assertRaises(ValueError):
                c.fine_sample(record("FINE", dict(row, **changes)), 1, row, old, 2.)

    def test_interleaving(self):
        prefix = ["SHEET_CADENCE_V1 g2 lead 256 6 hash\n", "COLUMNS ...\n",
                  "THERM 0 0 1 .9 1.1 0\n", record("FINE", state()), record("ROW", state())]
        trial = ["TRY 1 0.00390625 face 1 hash hash\n", "LIMIT 1 1\n",
                 "TRY 1 0.001953125 ok 3 - -\n", "LIMIT 1 1\n", "LIMIT 1 2\n", "LIMIT 1 3\n"]
        last = f"THERM 1 0.001953125 1 .9 1.1 {2*math.sinh(1/512/40)}\n"
        history = c.History(2.)
        lines = list(history.strip(iter(prefix+trial+[last])))
        self.assertEqual(lines, [prefix[0].replace("CADENCE", "TRACE"), prefix[1], prefix[4]]+trial)
        self.assertEqual(len(history.steps), 2)
        for bad in (prefix+trial, prefix[:2]+prefix[3:], prefix+trial[:-1]+[last, trial[-1]],
                    prefix[:-1]+[record("ROW", state(blend_peak=1.))]):
            with self.assertRaises(ValueError):
                list(c.History(2.).strip(iter(bad)))

    def test_window_measurements(self):
        history = c.History(2.)
        history.fine = [state(i, blend_work=i/640) for i in range(65)]
        history.steps = [dict(t=i/256, pressure=1., cooled=i/5120) for i in range(257)]
        legacy = c.o.window(history.fine[::4], 2.)
        w = c.measure(history, {"0-1": legacy})["0-1"]
        self.assertTrue(w["passed"])
        self.assertEqual(w["accepted"]["steps"], 256)
        for row in w["samples"].values():
            self.assertAlmostEqual(row["integrated_variance"], .02)
            self.assertAlmostEqual(row["integrated_variance_y"], .01)
            self.assertAlmostEqual(row["blend_over_cooling"], 2.)
            self.assertAlmostEqual(row["residual_over_cooling"], 0.)
        variable = [dict(t=t, cooled=.05*t, pressure=p) for t, p in ((0., 1.), (.75, 2.), (1., 3.))]
        self.assertAlmostEqual(c.accepted(variable, 2.)["pressure"], 1.75)
        history.fine[1]["pressure"] += .1
        self.assertFalse(c.measure(history, {"0-1": legacy})["0-1"]["passed"])

    def test_strict_limits(self):
        good = dict(pressure_error=0., residual_over_cooling=0., passed=True)
        self.assertTrue(c.limits(good, good, good)["passed"])
        for index, field, value in ((0, "pressure_error", -.0005), (2, "pressure_error", .0005),
                                    (0, "residual_over_cooling", .025),
                                    (0, "passed", False), (1, "passed", False), (2, "passed", False)):
            variants = [good, good, good]
            variants[index] = dict(good, **{field: value})
            self.assertFalse(c.limits(*variants)["passed"])


if __name__ == "__main__":
    unittest.main()
