import unittest

from vertical import HISTORY, energy, flux, history, moment, regression


class Vertical(unittest.TestCase):
    def test_regression(self):
        def frame(scale):
            return dict(C=[scale*z for z in flux.Z], K=[-z for z in flux.Z])

        r = regression([frame(0), frame(2), frame(0)])
        self.assertAlmostEqual(r["slope"], 1)
        self.assertAlmostEqual(r["relative_rms"], 2**-0.5)
        self.assertAlmostEqual(r["opposed_fraction"], 0.5)
        self.assertEqual((r["opposed"], r["total"]), (20, 60))
        self.assertAlmostEqual(r["C_out"], 5.5*6/61)
        self.assertAlmostEqual(regression([frame(-2)])["slope"], -2)
        self.assertIsNone(regression([dict(C=flux.Z, K=[0]*61)])["slope"])

    def test_moments(self):
        p = dict(mass=2, second=8, tiles={k: [2, 6] for k in ("1", "2", "5")})
        q = dict(mass=6, second=6, tiles={k: [4, 2] for k in ("1", "2", "5")})
        m = moment([p, q])
        self.assertEqual(m["second"], 14/8)
        self.assertEqual(m["tiles"]["1"]["within"], 0.75)
        p["tiles"]["2"] = [5, 6]
        with self.assertRaises(ValueError):
            moment([p, q])

    def test_energy(self):
        r = dict.fromkeys(HISTORY, 1)
        rows = [dict(r, time=0, cooled=0), dict(r, time=1, cooled=4, added=3, owed=2, energy=1.5)]
        self.assertAlmostEqual(energy(rows)["residual"], 0.125)
        self.assertFalse(energy(rows)["energy_ok"])
        rows[1]["energy"] = 1
        self.assertAlmostEqual(energy(rows)["residual"], 0)

    def test_rows(self):
        row = dict.fromkeys(HISTORY, 1)

        def line(i):
            return "\t".join(map(str, dict(row, time=i/10, steps=i).values()))+"\n"
        self.assertEqual(len(history(line(1)+line(2), 1, 2)), 2)
        for bad in (line(1), line(1)*2, line(1)+line(3), line(1)+line(2).replace("1", "nan")):
            with self.assertRaises(ValueError):
                history(bad, 1, 2)


if __name__ == "__main__":
    unittest.main()
