"""Small driver and release controls. No particle solver is executed."""
from copy import deepcopy
import io
import math
import unittest

import history as h
import decision as d


class History(unittest.TestCase):
    def test_scales(self):
        self.assertEqual(len(h.CASES), 8)
        for key, (eps, cap, eta) in h.CASES.items():
            tag, suffix = key.split("-")
            self.assertEqual(eps, {"eps005": .005, "eps020": .02}[tag])
            self.assertEqual((cap, eps*eta), (h.base.CASES[suffix][1], .01*h.base.CASES[suffix][2]))
            for stage in ("early", "late", "full"):
                args = h.arguments(stage, key)
                self.assertEqual(args[3:8], ["--gaussian-split-tsc", str(eps), "--block-step", str(eta), "12"])
                self.assertEqual(args[8:11], ["initial.csv", "100", "512"])
                self.assertEqual(float(args[-4]), 1. if stage == "late" else 1/64)
                self.assertEqual(float(args[-3]), cap)

    def test_epochs(self):
        for key, (_, cap, _) in h.CASES.items():
            for stage in ("early", "late", "full"):
                epochs, stops = h.schedule(stage, key)
                self.assertEqual(stops[0], 0)
                self.assertEqual(len(stops), len(epochs))
                self.assertEqual(len(h.files(stage)), len(stops)+3)
                for i in range(1, len(epochs)):
                    self.assertEqual(stops[i]-stops[i-1], math.ceil(math.log(epochs[i]/epochs[i-1])/cap))

    def test_configuration(self):
        config = """model=flat-lambda-cdm-gaussian-split-tsc-v1
softening_comoving=0.02
box_length=100
mesh_side=512
particles=262144
omega_m=0.308
hubble_today=100
g=43.0187083681447
max_log_step=0.00125
timestep=gaussian-split-adaptive-block-v1
acceleration_step_eta=0.0003125
maximum_bin=12
"""
        h.check_config(config, "eps020-joint")
        for key in set(h.CASES)-{"eps020-joint"}:
            with self.assertRaises(ValueError):
                h.check_config(config, key)
        for extra in ("maximum_bin=12\n", "x=0\n"):
            with self.assertRaises(ValueError):
                h.check_config(config+extra, "eps020-joint")

    def test_late_clock(self):
        step = math.exp(.0025)
        rows = [h.base.CLOCK, f"1,1,{step},0,3,7,2,2", f"1,1,{step},1,2,5,2,2",
                f"2,{step},1.0048,0,1,1,2,1", f"2,{step},1.0048,1,4,0,2,1"]
        def replay(data):
            return h.late_clock(io.StringIO("\n".join(data)), .0025, 5)
        self.assertEqual(replay(rows)["total_pair_kicks"], 13)
        for i, j, v in [(1, 1, .9), (1, 2, step-1e-10), (2, 3, 0), (3, 5, -2), (4, 6, 4),
                        (4, 7, 2), (2, 4, 3), (3, 0, 3)]:
            copy = rows[:]
            fields = copy[i].split(",")
            fields[j] = str(v)
            copy[i] = ",".join(fields)
            with self.assertRaises(ValueError):
                replay(copy)
        with self.assertRaises(ValueError):
            replay(rows[:3])
        with self.assertRaises(ValueError):
            replay([rows[0], f"1,1,{step},0,5,0,1,2", *rows[3:]])

    def cases(self):
        early, late = {}, {}
        for key, (eps, cap, _) in h.CASES.items():
            n = 2 if cap == .0025 else 4
            early[key] = dict(case=key, stage="early", clock=dict(steps=n//2))
            late[key] = dict(softening=eps, steps=n, mixed=n, reference=key.split("-")[0]+"-s123",
                             bands=[dict(low=a, high=b, passed=True)
                                    for a, b in zip([2, 4, 8, 12], [4, 8, 12, 16])], **d.LIMITS)
        return early, late

    def test_square(self):
        early, late = self.cases()
        self.assertEqual(d.release(early, late)[1], {"eps005": True, "eps020": True})
        for item, limit in d.LIMITS.items():
            changed = deepcopy(late)
            changed["eps005-fine"][item] = math.nextafter(limit, math.inf)
            self.assertEqual(d.release(early, changed)[1], {"eps005": False, "eps020": True})
        late["eps020-local"]["bands"][-1]["passed"] = False
        self.assertEqual(d.release(early, late)[1], {"eps005": True, "eps020": False})

    def test_inventory(self):
        early, late = self.cases()
        for field, value in [("reference", "eps010-s123"), ("mixed", 0), ("softening", .01),
                             ("bands", []), ("position_rms_over_softening", math.nan)]:
            changed = deepcopy(late)
            changed["eps020-coarse"][field] = value
            with self.assertRaises(ValueError):
                d.release(early, changed)
        for group in (early, late):
            key = "eps005-joint"
            item = group.pop(key)
            with self.assertRaises(ValueError):
                d.release(early, late)
            group[key] = item


if __name__ == "__main__":
    unittest.main()
