import unittest

from sheet import BASE, FAST, REQUIRED, matrix, measure, read, replay


class Audit(unittest.TestCase):
    def test_balance(self):
        rows = [dict(t=i/4, pressure=1, q=2.4, reynolds=1/30, gravity=0, viscous=0,
                     kinetic=1, potential=-1, rho_max=1, cooled=i/80, open=1e-10,
                     steps=20*i, halved=i) for i in range(2401)]
        m = measure("2-20-256-1", rows)
        self.assertTrue(all(m["checks"].values()))
        self.assertAlmostEqual(m["whole"]["alpha"], 1/90)
        self.assertAlmostEqual(m["whole"]["gap"], 0)
        self.assertFalse(measure("2-20-256-1", rows[:-1])["checks"]["complete"])
        rows[1200]["kinetic"] += 2
        m = measure("2-20-256-1", rows)
        self.assertTrue(m["checks"]["gap"])
        self.assertFalse(m["checks"]["quarters"])
        self.assertIsNone(measure("2-20-256-2", rows)["checks"])

    def test_matrix(self):
        runs = {n: dict(whole=dict(q={10: 2, 20: 2.5, 50: 3}[int(n.split("-")[1])])) for n in REQUIRED}
        self.assertEqual(list(matrix(runs).values()), [True]*15)
        runs["53-20-512-1"]["whole"]["q"] = 3.1
        self.assertFalse(matrix(runs)["53-20 grids"])
        self.assertFalse(matrix(runs)["53-20-512"])
        del runs["2-50-256-1"]
        self.assertIsNone(matrix(runs)["53-20-256"])

    def test_replay(self):
        row = dict.fromkeys(BASE.split(), 1)
        self.assertTrue(replay([row], [dict(row, seconds=2, open=0, cooled=3)])["passed"])
        self.assertFalse(replay([row], [dict(row, pressure=1+1e-9)])["passed"])
        self.assertFalse(replay([row, row], [row])["passed"])

    def test_damage(self):
        def raw(t, **values):
            row = dict(dict.fromkeys(FAST.split(), 1), t=t, magnetic=0, maxwell=0, ohmic=0, divergence=0)
            row.update(values)
            return ("\t".join(FAST.split())+"\n"+"\t".join(map(str, row.values()))+"\n").encode()
        self.assertEqual(len(read(raw(0), True)), 1)
        for packet in (raw(1), raw(0, q="nan"), raw(0, magnetic=0.1), raw(0, p_min=-1)):
            with self.assertRaises(ValueError):
                read(packet, True)


if __name__ == "__main__":
    unittest.main()
