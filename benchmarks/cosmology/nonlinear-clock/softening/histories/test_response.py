"""Scalar controls for full C1 response arithmetic and release inventories."""
import copy
import math
import unittest

import response as r


def body(x=0., vx=0., vy=0.):
    return dict(x=x, y=0., z=0., vx=vx, vy=vy, vz=0.)


def catalogue(count=25):
    bins = {str(b): dict(groups=count if b in (128, 256) else 0) for b in r.BINS[:-1]}
    return dict(bins=bins, particles=count*(128+256),
                same_group_pairs=count*(128*127+256*255)//2)


def overlap(c, b):
    common = min(c["particles"], b["particles"])
    shared = min(c["same_group_pairs"], b["same_group_pairs"])
    return dict(counts=[g["groups"] for g in c["bins"].values()], particles=c["particles"],
                entered=c["particles"]-common, left=b["particles"]-common,
                same_group_pairs=c["same_group_pairs"], reference_pairs=b["same_group_pairs"],
                common_pairs=shared, added_pairs=c["same_group_pairs"]-shared,
                lost_pairs=b["same_group_pairs"]-shared)


def band(modes, temporal=True, c=100., b=100., coherence=1.):
    return r.adaptive.signed(r.compare_power_statistics(
        modes, c, b, coherence*math.sqrt(c*b), r.POISSON, r.POWER, r.LIMITS if temporal else {}))


def fixture(admitted=r.OUTER, counts=None):
    names = r.inventory(r.matrix(admitted)[0])
    data = {k: body() for k in names}
    data["coarse"], data["fine"] = body(1., -1.), body(99., 1.)
    rows = []
    for index in (1, 2, 3):
        cats = {k: catalogue((counts or {}).get(k, 25)) for k in names}

        def compare(x, y, temporal):
            c, b = cats[x], cats[y]
            return dict(policy="rust_time" if temporal else "diagnostic",
                        power=[band(n, temporal) for n in r.adaptive.MODES],
                        haloes=r.compare_halo_bins(c, b, r.POLICY) if temporal and index == 3 else None,
                        membership=overlap(c, b))

        rows.append(r.assemble(index, data, cats, compare, admitted))
    return rows


class Response(unittest.TestCase):
    def test_inventory(self):
        for admitted, names in ((["eps005"], ["eps005_minus_eps010"]),
                                (["eps020"], ["eps010_minus_eps020"]),
                                (r.OUTER, ["eps005_minus_eps010", "eps010_minus_eps020"])):
            rows = fixture(admitted)
            result = r.summarize(rows, admitted)
            self.assertTrue(result["passed"])
            self.assertEqual(len(result["timing"]), 1+len(admitted))
            self.assertEqual(result["diagnostic_pairs"], names)
            self.assertEqual(len(rows[0]["snapshots"]), 4*(1+len(admitted)))
            if len(admitted) == 1:
                with self.assertRaises(ValueError):
                    r.summarize(rows)  # A partial receipt cannot select its own release.
        for invalid in ([], ["eps010"], ["eps005", "eps005"], ["eps010", "eps020"]):
            with self.assertRaises(ValueError):
                r.matrix(invalid)

    def test_vectors(self):
        coarse = r.delta(body(5., 3., 4.), body())
        fine = r.delta(body(95., -4., 3.), body())
        self.assertEqual(r.rms(coarse["velocity"]), r.rms(fine["velocity"]))
        result = r.clock_difference(coarse, fine)
        self.assertEqual(result["position"], dict(rms=10., relative=2.))
        self.assertAlmostEqual(result["velocity"]["rms"], math.sqrt(50))
        self.assertAlmostEqual(result["velocity"]["relative"], math.sqrt(2))
        null = r.clock_difference(coarse, r.delta(body(), body()))
        for v in null.values():
            self.assertEqual(v, dict(rms=5., relative=None))
        response = fixture()[0]["response"]
        self.assertEqual(response["eps005_minus_eps010"]["clocks"]["coarse"]["candidate"],
                         "eps005-coarse")
        second = response["eps010_minus_eps020"]
        self.assertEqual(second["clocks"]["fine"]["reference"], "eps020-fine")
        self.assertEqual(second["clock_difference"]["coarse_fine"]["velocity"]["relative"], 2.)

    def test_periodic(self):
        delta = r.delta(body(.25, 99.), body(99.75, -99.))
        self.assertEqual(delta["position"], (.5, 0., 0.))
        self.assertEqual(delta["velocity"], (198., 0., 0.))
        c = r.delta(body(49.), body())
        f = r.delta(body(51.), body())
        self.assertEqual(r.clock_difference(c, f)["position"], dict(rms=2., relative=2/49))
        self.assertEqual(r.minimum_image(50.), -50.)
        self.assertEqual(r.minimum_image(-50.), -50.)
        self.assertEqual(r.minimum_image(1e-18), 1e-18)

    def test_membership(self):
        # Same group counts and sizes can hide exchanged IDs and different pairs.
        c, b = catalogue(), catalogue()
        changes = overlap(c, b)
        changes.update(entered=2, left=2, common_pairs=c["same_group_pairs"]-254,
                       added_pairs=254, lost_pairs=254)
        r.check_membership(changes, c, b)
        for k in ("particles", "left", "entered", "common_pairs", "added_pairs",
                  "lost_pairs", "same_group_pairs", "reference_pairs"):
            with self.assertRaises(ValueError):
                r.check_membership(dict(changes, **{k: changes[k]+1}), c, b)
        moved = overlap(catalogue(26), b)
        self.assertEqual(moved["entered"], 384)
        self.assertEqual(moved["left"], 0)
        self.assertEqual(moved["added_pairs"], (128*127+256*255)//2)
        r.check_membership(moved, catalogue(26), b)

    def test_power(self):
        rows = fixture()
        diag = rows[0]["response"]["eps005_minus_eps010"]["clocks"]["fine"]["power"]
        diag[0] = band(112, False, c=60., coherence=.1)
        self.assertAlmostEqual(diag[0]["signed_difference"], -.4)
        self.assertIsNone(diag[0]["passed"])
        self.assertTrue(r.summarize(rows)["passed"])
        time = rows[1]["timing"]["eps020"]["coarse_local"]["power"]
        for failed in (band(112, c=102.), band(112, coherence=.998),
                       band(112, c=4*r.POISSON, b=4*r.POISSON)):
            time[0] = failed
            result = r.summarize(rows)
            self.assertFalse(result["passed"])
            self.assertEqual(result["timing"]["eps020"]["coarse_local"]["passing_bands"], 11)
        time[0]["passed"] = True
        with self.assertRaises(ValueError):
            r.summarize(rows)

    def test_haloes(self):
        for counts in ({"fine": 19}, {"coarse": 31}):
            rows = fixture(counts=counts)
            result = r.summarize(rows)
            self.assertFalse(result["passed"])
            self.assertFalse(result["timing"]["eps010"]["coarse_fine"]["haloes_passed"])
            bins = rows[-1]["timing"]["eps010"]["coarse_fine"]["haloes"]
            self.assertEqual(set(bins), {"128", "256"})
            self.assertTrue(all(b["resolved"] == ("fine" not in counts) for b in bins.values()))
        # Different softenings may have arbitrarily different counts at fixed clock.
        rows = fixture(counts={"eps020-"+k: 100 for k in r.CLOCKS})
        self.assertTrue(r.summarize(rows)["passed"])
        self.assertIsNone(rows[-1]["response"]["eps010_minus_eps020"]["clocks"]["fine"]["haloes"])

    def test_missing(self):
        original = fixture()
        for change in (
                lambda e: e.pop(),
                lambda e: e[0]["snapshots"].pop("joint"),
                lambda e: e[1]["timing"].pop("eps020"),
                lambda e: e[2]["timing"]["eps005"].pop("fine_joint"),
                lambda e: e[0]["timing"]["eps010"]["local_joint"]["power"].clear(),
                lambda e: e[2]["timing"]["eps005"]["coarse_local"]["haloes"].pop("128"),
                lambda e: e[2]["response"].pop("eps005_minus_eps010"),
                lambda e: e[1]["response"]["eps010_minus_eps020"]["clocks"].pop("fine"),
                lambda e: e[0]["response"]["eps005_minus_eps010"]["clock_difference"].clear(),
                lambda e: e[1]["timing"]["eps010"]["coarse_fine"].update(reference="local")):
            rows = copy.deepcopy(original)
            change(rows)
            with self.assertRaises(ValueError):
                r.summarize(rows)


if __name__ == "__main__":
    unittest.main()
