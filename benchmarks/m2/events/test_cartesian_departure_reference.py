"""Controls for the exact initial-epoch face and cell moment reference."""
from fractions import Fraction as Q
from itertools import product
import math
import unittest

from cartesian_departure_reference import (
    Catalog, MONOMIALS, ZERO, ZERO_MOMENTS, axis, catalogue_departure,
    edge_integrals, scale,
)


def owner(i):
    return f"{i:032x}"


def literal(axes, velocity):
    lines = ["domain periodic 0 0 0 1 1 1"]
    for i, point in enumerate(product(*axes)):
        text = " ".join(str(float(x)) for x in point)
        speeds = " ".join(str(float(x)) for x in velocity(point))
        lines.append(f"cell {owner(i)} {text} 0 0 0 {speeds} 0")
    return ("\n".join(lines)+"\n").encode()


class CartesianDepartureTests(unittest.TestCase):
    def test_exact_envelope_integrates_surface_moments_across_the_switch(self):
        ascending = (Q(0), Q(1))
        descending = (Q(1), Q(0))
        area = edge_integrals(ZERO, axis(0), [ascending, descending], min)
        self.assertEqual(area, [Q(1,4), Q(1,8), 0, 0, Q(7,96), 0, 0, 0, 0, 0])
        strip = edge_integrals(ZERO, axis(0), [(Q(-1,2), Q(1,2)), (Q(0), Q(0))], max)
        self.assertEqual(strip[:2], [Q(1,8), Q(5,48)])

    def test_rigid_periodic_self_contacts_have_zero_owner_chart_rates(self):
        data = literal([(Q(1,4),)]*3, lambda p: (Q(1,8), Q(3,8), Q(-1,2)))
        catalog = Catalog.from_bytes(data)
        for side in (-1, 1):
            contacts, cells = catalogue_departure(catalog, side)
            self.assertEqual(len(contacts), 13)
            self.assertEqual(sum(r[0] == 1 for r in contacts.values()), 3)
            self.assertEqual(cells[owner(0)], ([Q(1), 0, 0, 0], [0, 0, 0, 0]))
            self.assertTrue(all(r[2] == ZERO_MOMENTS for r in contacts.values()))

    def test_cartesian_axial_motion_matches_exact_quartic_face_trajectories(self):
        coordinates = (Q(1,8), Q(7,16), Q(13,16))
        catalog = Catalog.from_bytes(literal([coordinates]*3, lambda p: (p[0]/4, p[1]/8, p[2]/16)))
        index = (1, 1, 1)
        selected = (0, 1, 0)
        peer, image, _, _ = catalog.neighbour(index, selected, 1)
        key = (catalog.cells[index].id, peer, *image)
        self.assertLess(key[0], key[1])

        def exact_face(time, factors):
            bounds = []
            for k in range(3):
                neighbours = [catalog.neighbour(index, axis(k, side), 1)[2:] for side in (-1, 1)]
                bounds.append(tuple((d[k] + time * rate[k])/2 for d, rate in neighbours))
            return bounds[1][1] ** factors.count(1) * math.prod(
                (bounds[k][1]**e-bounds[k][0]**e)/e
                for k, e in ((0, factors.count(0)+1), (2, factors.count(2)+1))
            )

        step = Q(1,128)
        for sign in (-1, 1):
            faces, _ = catalogue_departure(catalog, sign)
            self.assertTrue(all(row[2] == ZERO_MOMENTS for row in faces.values() if row[0] != 1))
            _, moments, derivative = faces[key]
            for factors, old, rate in zip(MONOMIALS, moments, derivative):
                change = sum(w*exact_face(k*step, factors) for k, w in [(-2,1),(-1,-8),(1,8),(2,-1)])/(12*step)
                self.assertEqual(old, axis(1, exact_face(0, factors)))
                self.assertEqual(rate, axis(1, sign*change))

    def test_shear_reverses_the_first_order_diagonal_strip(self):
        coordinates = (Q(1,4), Q(3,4))
        catalog = Catalog.from_bytes(literal([coordinates]*3, lambda p: (Q(1,4) if p[1] > Q(1,2) else 0, 0, 0)))
        future, _ = catalogue_departure(catalog, 1)
        past, _ = catalogue_departure(catalog, -1)
        born = (owner(0), owner(6), -1, 0, 0)
        disappears = (owner(0), owner(6), 0, 0, 0)
        rank, initial, rate = future[born]
        self.assertEqual(rank, 2)
        self.assertEqual(initial, ZERO_MOMENTS)
        normal_area = (Q(-1,8), Q(1,8), Q(0))
        self.assertEqual(rate[0], normal_area)
        self.assertEqual(rate[1], scale(normal_area, Q(-1,4)))
        self.assertEqual(rate[2], scale(normal_area, Q(1,4)))
        self.assertEqual(rate[3], ZERO)
        self.assertEqual(rate[-1], scale(normal_area, Q(1,48)))
        self.assertEqual(future[disappears][2], ZERO_MOMENTS)
        self.assertEqual(past[born][2], ZERO_MOMENTS)
        self.assertEqual(past[disappears][2][0], (Q(1,8), Q(1,8), Q(0)))

    def test_incomplete_product_and_unpinned_winding_are_rejected(self):
        coordinates = (Q(1,4), Q(3,4))
        data = literal([coordinates]*3, lambda p: (0, 0, 0))
        with self.assertRaisesRegex(ValueError, "complete Cartesian product"):
            Catalog.from_bytes(b"\n".join(data.splitlines()[:-1]))
        with self.assertRaisesRegex(ValueError, "initial epoch winding"):
            Catalog.from_bytes(data.replace(b" 0 0 0 0.0", b" 1 0 0 0.0", 1))
