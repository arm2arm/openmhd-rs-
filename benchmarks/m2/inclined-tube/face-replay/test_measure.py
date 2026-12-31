"""Independent arithmetic and corruption controls on small inputs."""
import copy
import unittest

from measure import HISTORIES, MODES, flux_rows, ledger, prefixes


class Reader(unittest.TestCase):
    def test_ledger(self):
        # Both intervals have nonzero recovery and axial cancellation.
        rows = {0: {}, 2: dict(energy=.875, axial=.125)}
        trials = [((3., .5), (1., 0.), (2., .75)), ((4., .5), (3., 1.), (3.5, .25))]
        history = ledger(rows, 4., trials)
        self.assertEqual(history, [(1., 0.), (.5, .375), (.875, .125)])
        self.assertEqual(rows[2]["energy_changes"],
                         dict(face=.25, recovery=-.375, raw=-.5, correction=.375))
        self.assertEqual(rows[2]["axial_changes"],
                         dict(face=.125, recovery=0., raw=.125, correction=0.))
        with self.assertRaisesRegex(ValueError, "budget"):
            rows[2]["energy"] = .9
            ledger(rows, 4., trials)

    def test_damage(self):
        def read(j=1, cfl=.5, error=0., pressure=0.):
            values = [1., 0., 0.]*3 + [cfl, pressure, error, 1e-14, .3, .2, .1]
            return "\n".join("1 %s %s %s" % (k, "f"*64, " ".join(map(str, values)))
                             for k in (0, j))
        self.assertEqual(len(list(flux_rows(read(), 2))), 2)
        for log in (read(0), read(cfl=1.001), read(error=1.1e-11), read(pressure=2e-12),
                    read(cfl=float("nan")), read()[:-4], read()+"\nextra"):
            with self.assertRaises(ValueError):
                list(flux_rows(log, 2))

    def test_prefix(self):
        short = dict(runs={w: dict(prefix=dict(stage="a", flux="b", frames=["f", "g"]))
                           for w in MODES}, frames={w: [0, 1] for w in HISTORIES})
        full = copy.deepcopy(short)
        for data in full["frames"].values():
            data.append(2)
        prefixes(short, full)
        for key in ("stage", "flux", "frames"):
            changed = copy.deepcopy(full)
            changed["runs"]["shared"]["prefix"][key] = "x"
            with self.assertRaisesRegex(ValueError, "prefix"):
                prefixes(short, changed)
        full["frames"]["coupled"][1] = 4
        with self.assertRaisesRegex(ValueError, "samples"):
            prefixes(short, full)
