"""Independent arithmetic and rejection controls. One method per REANA workflow."""
import json
import math
import tempfile
import unittest
from pathlib import Path

from observers import apertures, observe


def halo(key, x, r=0.25):
    return dict(leader=key, centre=[x, 0, 0], r90=r, retained=True, fof=dict(count=64, mass=100))


def particle(key, x, mass=10):
    return dict(id=f"{key:032x}" if type(key) is int else key, xyz=[x, 0, 0], mass=mass)


class Observers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.spec = dict(run="coarse", side=4, h=.5, box=2, units="1e10 Msun/h, comoving Mpc/h",
                         segments=["one"], holes=True, winds=True, start_a=.1, initial_baryons=100)
        self.tables = {
            "sources": [
                "step a dt_s expected_sfr_msun_yr expected_step drawn_step stars elapsed_s gas formed returned expected drawn",
                "1 .2 31557600 8e10 4 0 0 31557600 99 5 1 4 0",
                "2 .4 94672800 8e10 12 10 1 126230400 88.5 20 4 16 10"],
            "births": ["step a elapsed_s id parent mass", "2 .4 126230400 00000000000000000000000000000080 00000000000000000000000000000001 10"],
            "holes": ["step a host_stars mass seeded_step accreted_step seeded accreted",
                      "1 .2 0 1 1 0 1 0", "2 .4 10 1.5 0 .5 1 .5"],
            "winds": ["step a events launched_kg", "1 .2 4 3e42", "2 .4 9 6e42"],
        }

    def write(self, name):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        for key, lines in self.tables.items():
            (folder / (key + ".tsv")).write_text("\n".join(lines).replace(" ", "\t") + "\n")

    def run_source(self):
        self.write("one")
        return observe(self.spec, self.root)["source"]

    def snapshot(self, step=2, a=.4, stars=None, **overrides):
        meta = {k: self.spec[k] for k in ("run", "box", "units", "side")}
        meta.update(a=a, step=step)
        hp, pp = f"h{step}.json", f"p{step}.json"
        (self.root / hp).write_text(json.dumps(dict(meta=meta, halos=[halo(7, 0)])))
        meta.update(overrides)
        (self.root / pp).write_text(json.dumps(dict(meta=meta, particles=dict(stars=stars))))
        return dict(a=a, step=step, halos=hp, particles=pp)

    def test_driver(self):
        headers = {
            "sources": "step a z dt_s expected_sfr_msun_yr expected_step drawn_step stars elapsed_s gas gas_metals formed returned expected drawn new_metals stellar_metals px py pz cooled heated supernovae stellar_thermal stellar_kinetic scaled_thermal scaled_binding",
            "births": "step a elapsed_s id parent mass metals thermal x y z u v w",
            "winds": "step a fraction loading earned_J pending_J spent_J events launched_kg scaled_wind",
            "holes": "step a host_stars mass metals x y z u v w active_since radius_kpc_h density_kg_m3 sound_m_s bondi_kg_s eddington_kg_s actual_kg_s seeded_step accreted_step heat_step swallowed_step seeded accreted heat swallowed scaled_exchange",
        }
        for kind, columns in headers.items():
            short, *lines = self.tables[kind]
            self.tables[kind] = [columns]
            for line in lines:
                row = dict(zip(short.split(), line.split()))
                self.tables[kind].append(" ".join(row.get(k, "0") for k in columns.split()))
        self.tables["births"][1] = self.tables["births"][1].replace("80 ", "ab ")
        point = particle(171, .125)
        point["id"] = point["id"].upper()
        self.spec["snapshots"] = [self.snapshot(stars=[point])]
        self.write("one")
        out = observe(self.spec, self.root)
        self.assertEqual(out["snapshots"][0]["pairs"][0]["stars"], 10)
        self.assertEqual(out["source"]["epochs"][1]["residual_msun"], 0)

    def test_entity(self):
        row = self.tables["births"][1]
        for bad in ("80", "1" * 32, "0" * 31 + "g"):
            self.tables["births"][1] = row.replace("0" * 30 + "80", bad)
            with self.assertRaises(ValueError):
                self.run_source()
        stars = [particle("0" * 30 + suffix, .5) for suffix in ("ab", "AB")]
        with self.assertRaisesRegex(ValueError, "duplicate carrier"):
            apertures(2, [halo(7, 0)], dict(stars=stars))

    def test_rates(self):
        out = self.run_source()
        self.assertEqual(out["volume_comoving_mpc3"], 64)
        self.assertEqual(out["mean_density"], dict(formed=1562500000, returned=312500000,
                                                    expected=1250000000, drawn=781250000))
        first, last = out["epochs"]
        self.assertEqual(first["interval_density"]["drawn"], 0)
        self.assertEqual(first["interval_density"]["formed"], 1562500000)
        self.assertEqual(last["retained_msun"], 2e11)
        self.assertTrue(math.isclose(last["interval_density"]["drawn"], 2e11 / 192, rel_tol=1e-10))

    def test_resolution(self):
        a = self.run_source()
        self.spec.update(run="fine", side=8, segments=["two"])
        self.tables["sources"][1:] = ["1 .4 126230400 8e10 16 10 2 126230400 88.5 20 4 16 10"]
        self.tables["holes"][1:] = ["1 .4 10 1.5 1 .5 1 .5"]
        self.tables["winds"][1:] = ["1 .4 9 6e42"]
        self.tables["births"][1:] = ["1 .4 126230400 00000000000000000000000000000400 00000000000000000000000000000007 3", "1 .4 126230400 00000000000000000000000000000401 00000000000000000000000000000008 7"]
        self.write("two")
        b = observe(self.spec, self.root)["source"]
        self.assertEqual(a["mean_density"], b["mean_density"])
        self.assertEqual(b["epochs"][0]["stars"], 2)
        self.assertEqual(b["epochs"][0]["baryons_msun"], 2e12)

    def test_budget(self):
        first, last = self.run_source()["epochs"]
        self.assertEqual(first["hole_msun"], 2e10)
        self.assertEqual(last["hole_ledger_msun"]["accreted"], 1e10)
        self.assertEqual(last["baryons_msun"], 2e12)
        self.assertEqual(last["residual_msun"], 0)
        self.assertEqual(last["kick_events"], 9)
        self.assertTrue(math.isclose(last["kicked_msun"], 6e42 * 6.67430e-11 / 1.3271244e20,
                                     rel_tol=1e-10))
        self.assertGreater(last["kicked_msun"], last["baryons_msun"])
        self.tables["sources"][2] = self.tables["sources"][2].replace("88.5", "88")
        self.assertEqual(self.run_source()["epochs"][1]["residual_msun"], -1e10)

    def test_unavailable(self):
        for k in ("holes", "winds", "births"):
            del self.tables[k]
        out = self.run_source()
        self.assertFalse(out["verified_births"])
        for k in ("kicked_msun", "baryons_msun", "residual_msun", "hole_msun"):
            self.assertIsNone(out["epochs"][0][k])
        self.spec.update(winds=False, holes=False, initial_baryons=None)
        epoch = self.run_source()["epochs"][0]
        self.assertEqual(epoch["kicked_msun"], 0)
        self.assertEqual(epoch["hole_msun"], 0)
        self.assertIsNone(epoch["residual_msun"])

    def test_restart(self):
        original = self.run_source()
        self.write("continued")
        self.spec["segments"].append("continued")
        self.assertEqual(self.run_source(), original)
        self.tables["sources"][2] = self.tables["sources"][2].replace("88.5", "89")
        with self.assertRaisesRegex(ValueError, "conflicting restart"):
            self.run_source()

    def test_births(self):
        birth = self.tables["births"][1]
        for rows in ([birth, birth], [], [birth[:-2] + "9"], [birth.replace(".4", ".3")]):
            self.tables["births"][1:] = rows
            with self.assertRaises(ValueError):
                self.run_source()

    def test_steps(self):
        rows = self.tables["sources"]
        first, last = rows[1:]
        for altered in ([last], [last, first], [first, first], [first, "3" + last[1:]],
                        [first, last.replace(".4", ".1")], [first, last.replace("126230400", "999")],
                        [first, last.replace("8e10", "0")], [first, last.replace("20 4", "20 3")],
                        [first, last.replace("16 10", "16 9")], [first, last.replace("88.5", "nan")]):
            rows[1:] = altered
            with self.assertRaises(ValueError):
                self.run_source()

    def test_transfers(self):
        self.tables["holes"][2] = "2 .4 10 2 0 .5 1 .5"
        with self.assertRaisesRegex(ValueError, "BH mass"):
            self.run_source()
        self.tables["holes"][2] = "2 .4 10 1.5 0 .5 1 .5"
        self.tables["winds"][2] = "2 .4 8 1e42"
        with self.assertRaisesRegex(ValueError, "wind"):
            self.run_source()

    def test_periodic(self):
        data = dict(stars=[particle(1, 1.875, 3), particle(2, 1, 7)],
                    gas=[particle(3, .25, 4)], holes=[])
        out = apertures(2, [halo(7, 0)], data)
        self.assertEqual(out["pairs"][0], dict(leader=7, dm_fof=100, r90=.25, stars=3, gas=4, holes=0))
        self.assertEqual(out["inventory"]["stars"]["field"], 7)

    def test_overlap(self):
        # First tied at d/R=.5, second nearer in absolute distance to the smaller halo.
        groups = [halo(9, 0, .5), halo(7, .375, .25)]
        points = [particle(1, .25, 5), particle(2, .21875, 4)]
        out = apertures(2, groups, dict(stars=points))
        self.assertEqual(out["inventory"]["stars"]["overlap_count"], 2)
        self.assertEqual([p["stars"] for p in out["pairs"]], [5, 4])
        self.assertEqual(out, apertures(2, groups[::-1], dict(stars=points[::-1])))

    def test_coeval(self):
        self.spec["snapshots"] = [self.snapshot(1, .2, []), self.snapshot(stars=[particle(128, 1.875)])]
        self.write("one")
        results = observe(self.spec, self.root)["snapshots"]
        self.assertEqual([r["pairs"][0]["stars"] for r in results], [0, 10])
        self.assertIsNone(results[0]["pairs"][0]["gas"])
        self.spec["snapshots"] = [self.snapshot()]
        self.assertIsNone(observe(self.spec, self.root)["snapshots"][0]["pairs"][0]["stars"])
        for overrides in (dict(run="changed"), dict(side=8), dict(box=4), dict(units="kg")):
            self.spec["snapshots"] = [self.snapshot(**overrides)]
            with self.assertRaisesRegex(ValueError, "wrong snapshot"):
                observe(self.spec, self.root)
        for options in (dict(a=.35), dict(stars=[particle(99, 1)])):
            self.spec["snapshots"] = [self.snapshot(**options)]
            with self.assertRaises(ValueError):
                observe(self.spec, self.root)

    def test_catalogue(self):
        for p in (particle(2, 2), particle(3, -1), particle(4, 1, 0), particle(True, 1),
                  particle(5, 1, math.inf), particle(1, 1)):
            with self.assertRaises(ValueError):
                apertures(2, [halo(7, 0)], dict(stars=[particle(1, 0)], gas=[p]))
        with self.assertRaises(ValueError):
            apertures(2, [halo(7, 0), halo(7, .5)], {})


if __name__ == "__main__":
    unittest.main()
