"""Synthetic periodic profiles and conserved lab states for the ridge diagnostic."""
from hashlib import sha256
import unittest

import ridges as r


def cells(rho):
    n = len(rho)
    h = r.L/n
    result = []
    for j in range(n):
        for i, density in enumerate(rho):
            x = h*(i+.5)-r.L/2
            mass = h*h*density*(1.5 if j % 2 else .5)
            u, v, w = 2.*(j % 2), 0.25-r.S*x, -.125
            energy = 1.5*h*h+.5*mass*(u*u+v*v+w*w)
            result.append((mass, mass*u, mass*v, mass*w, energy))
    return result


class Ridges(unittest.TestCase):
    def test_periodic_peak(self):
        rho = [8., 2., 1., 1., 1., 1., 2., 8.]
        level = r.widths(rho, 4.)
        self.assertEqual(level["above"], 2)
        arc, = level["components"]
        self.assertEqual((arc["first"], arc["last"], arc["peak"]), (7, 0, 0))
        self.assertAlmostEqual(arc["mass_fraction"], 2/3)
        self.assertAlmostEqual(arc["width_cells"], 1+4/3)
        self.assertAlmostEqual(arc["width"], 1+4/3)
        for j in range(8):
            shifted = rho[j:]+rho[:j]
            self.assertEqual(r.widths(shifted, 4.)["primary_cells"], arc["width_cells"])

    def test_pedestal_and_ties(self):
        weak = r.measure(cells([3., 4., 3., 3.]*2), 2., 8)
        self.assertEqual(weak["half_peak"]["above"], 8)
        self.assertIsNone(weak["metrics"]["half_peak_cells"])
        self.assertEqual([a["peak"] for a in weak["half_contrast"]["components"]], [1, 5])
        self.assertAlmostEqual(weak["metrics"]["half_contrast_cells"], 1.)
        flat = r.measure(cells([1.]*8), 2., 8)
        self.assertIsNone(flat["metrics"]["half_contrast_cells"])
        self.assertEqual(flat["metrics"]["effective_columns"], 8.)
        # A centre exactly at the level is a crossing, not part of either run.
        pair = r.widths([4., 2., 4., 1., 1., 1., 1., 1.], 2.)
        self.assertEqual(pair["above"], 2)
        self.assertEqual(len(pair["components"]), 2)

    def test_weighted_peculiar_velocities(self):
        profile = [1., 2., 3., 4.]*4
        data = cells(profile)
        for i, row in enumerate(r.columns(data, 2., 16)):
            self.assertEqual(row["density"], profile[i])
            self.assertEqual(row["pressure"], 1.5)
            self.assertEqual((row["u"], row["v"], row["w"]), (1.5, .25, -.125))
        for bad in (data[:-1], [(0., 0., 0., 0., 1.)]+data[1:],
                    [(*data[0][:4], 0.)]+data[1:], [(*data[0][:4], float("nan"))]+data[1:]):
            with self.assertRaises(ValueError):
                r.columns(bad, 2., 16)

    def test_contiguous_concentration(self):
        rho = [8., 2., 1., 1., 1., 1., 2., 8.]
        result = r.measure(cells(rho), 2., 8)
        m = result["metrics"]
        self.assertAlmostEqual(m["mass_fraction_2"], 16/24)
        self.assertAlmostEqual(m["mass_fraction_4"], 20/24)
        self.assertEqual(m["mass_fraction_8"], 1.)
        self.assertAlmostEqual(m["effective_columns"], 24**2/140)
        self.assertEqual(m["max_adjacent_ratio"], 4.)
        self.assertEqual(m["max_converging_jump"], 0.)
        self.assertEqual(m["max_abs_peculiar_y_jump"], 0.)
        self.assertEqual([row["i"] for row in result["peak_neighbours"]], [5, 6, 7, 0, 1, 2, 3])

    def test_cell_blocks(self):
        a, b = "a"*64, "b"*64
        cell = "CELL 1 0 0 0 2\n"
        def block(t, digest):
            return [f"ROW {t} 1\n", "CELLS 64\n"]+[cell]*64+[f"CHECKPOINT {digest}\n"]
        first, last = block(6, a), block(12, b)
        lines = first+last+[f"COMPLETE {b}\n"]
        def scan(rows, end_digest=b):
            return list(r.frames(iter(rows), 8, 12, {"6": a, "12": end_digest}))
        records = scan(lines)
        self.assertEqual([x[0] for x in records], [6, 12])
        self.assertEqual(records[0][-1], sha256((64*cell).encode("ascii")).hexdigest())
        for bad in (lines[1:], lines[:-1], lines+["extra\n"], lines[:3]+lines[4:],
                    first+block(6, b)+lines[-1:], lines[:-1]+[f"COMPLETE {a}\n"]):
            with self.assertRaises(ValueError):
                scan(bad)
        with self.assertRaises(ValueError):
            scan(first+block(12, a)+[f"COMPLETE {a}\n"], a)

    def test_matched_differences(self):
        results = {}
        for method, shift in (("extended", 0), ("balanced", 3)):
            values = {}
            for gas, amplitude in (("g2", 7), ("g53", 5)):
                for cap in (256, 512):
                    values[f"{gas}-axis-{cap}-6"] = dict(metrics=dict(
                        peak=shift+amplitude+cap/256, half_peak_cells=2 if shift else None))
            results[method] = values
        changes = r.compare(results, 6)
        for field, expected in (("balanced_minus_extended", 3), ("g53_minus_g2", -2),
                                ("cap_512_minus_256", 1)):
            self.assertEqual(len(changes[field]), 4)
            self.assertTrue(all(v["peak"] == expected for v in changes[field].values()))
        self.assertIsNone(changes["balanced_minus_extended"]["g2-axis-256-6"]["half_peak_cells"])


if __name__ == "__main__":
    unittest.main()
