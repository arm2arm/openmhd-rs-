"""Small exact ledgers for the independent signed-work reader."""
import unittest
from measure import m, reconstruct, extra


def fixture():
    # The gas sees an external potential. Two old unit masses on the
    # left become one. The point-only binding vanishes in this example.
    def state(mass, receipt, kd):
        gas = [dict(mass=x, energy=10.+e, px=0., py=0., pz=0.) for x, e in zip(mass, receipt)]
        return dict(a=1., eg=20+sum(receipt), kd=kd), dict(gas=gas), {}

    def field(u, p):
        return dict(u=u, u_gas=0.), dict(gas=[dict(phi=x, x=0., y=0., z=0.) for x in p])

    start = state([2., 1.], [0., 0.], 0.)
    end = state([1., 2.], [1.25, 2.75], 3.)
    forces = [field(-8., [-2., -4.]), field(-15., [-3., -6.])]
    pair = dict(evaluations=1, h0=0., h1=0., c00=-8., c11=-15., c01=-11., c10=-12.,
                point_work=3., volume_work=4.)
    owners = [dict(cross0=-3., cross1=-2., opening=0., kinetic=0., closing=1.25,
                   motion=0., transfer=1.25),
              dict(cross0=-5., cross1=-5., opening=0., kinetic=0., closing=2.75,
                   motion=1.5, transfer=1.25)]
    flux = [dict(lo=0, hi=1, mass=1.)]
    sources = [({}, [dict(e0=10., e1=10.) for _ in owners]) for _ in range(2)]
    step = dict(k0=0.5, k1=0.5, drift=1., gas_work=4., magnetic=0., defect=0.)
    return pair, owners, start, end, forces, flux, sources, step


class Work(unittest.TestCase):
    def test_exact_and_reversed(self):
        data = fixture()
        expected = reconstruct(*data)
        delta, budget = expected
        self.assertEqual(delta, [1.25, 2.75])
        self.assertEqual((budget["geometry"], budget["transfer"], budget["point"]), (1.5, 2.5, 3.))
        data[5][0].update(lo=1, hi=0, mass=-1.)
        self.assertEqual(reconstruct(*data), expected)

    def test_inconsistent_potential(self):
        data = fixture()
        data[1][1]["cross1"] += 1e-8
        with self.assertRaisesRegex(ValueError, "reciprocity"):
            reconstruct(*data)

    def test_owner_redistribution(self):
        data = fixture()
        data[1][0]["transfer"] += 1e-8
        data[1][1]["transfer"] -= 1e-8
        with self.assertRaisesRegex(ValueError, "owner transfer"):
            reconstruct(*data)

    def test_bad_rows(self):
        raw = ("OWNER i=2 id=1 cross0=2 cross1=3 motion=0 transfer=0 "
               "opening=0 kinetic=0 closing=0")
        for changed in ("", raw+" extra=0", raw.replace("id=1", "id=2"),
                        raw.replace("motion=0", "motion=nan"), raw.replace("id=1", "id=1.0")):
            with self.assertRaises(ValueError):
                extra(m.Records(changed.encode()), "OWNER", i=2, id=1)


if __name__ == "__main__":
    unittest.main()
