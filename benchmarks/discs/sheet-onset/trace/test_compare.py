"""Small synthetic controls for the trace comparator, with no simulation inputs."""
from copy import deepcopy
import unittest

import compare as c


class Compare(unittest.TestCase):
    def test_inventory(self):
        names = {f"{g}-{m}-{r}-6" for g in ("g2", "g53") for m in ("axis", "lead", "phase")
                 for r in (256, 512)} | {"control-g2-lead-256-6", "control-g53-lead-256-6"}
        jobs = {k: {"args": []} for k in names | {"inventory"}}
        c.inventory(jobs, names)
        for key in ("g2-axis-512-6", "control-g53-lead-256-6"):
            with self.assertRaises(ValueError):
                c.inventory(jobs, names-{key})
            with self.assertRaises(ValueError):
                c.inventory({k: job for k, job in jobs.items() if k != key}, names)
        with self.assertRaises(ValueError):
            c.inventory(dict(jobs, extra={"args": ["timeout", "5400", "./solver", "trace"]}), names)

    def test_physical_identity(self):
        def lines(tag, digest):
            return [f"SHEET_{tag}_V1 g2 lead 256 6 {digest}\n", "COLUMNS t steps\n", "ROW 0 0\n",
                    f"TRY 1 0.00390625 face 1 {digest} {digest}\n", "LIMIT 1 1 0 1 3 2 1 1 1\n",
                    "TRY 1 0.001953125 ok 3 - -\n", "ROW 6 3000\n", "CELLS 1\n", "CELL 1 2 3 4 5\n",
                    f"CHECKPOINT {digest}\n", f"COMPLETE {digest}\n"]

        old, new = lines("DYADIC", "a"*64), lines("TRACE", "b"*64)
        self.assertEqual(list(c.matched(iter(new), iter(old), True)), new)
        changed = new.copy()
        changed[3] = changed[3].replace("b"*64, "c"*64, 1)
        with self.assertRaises(ValueError):
            list(c.matched(iter(changed), iter(old), True))
        for i in (2, 3, 4, 5, 6, 8):
            changed = new.copy()
            changed[i] = changed[i].replace(" ", "  ", 1)
            with self.assertRaises(ValueError):
                list(c.matched(iter(changed), iter(old), True))
            if i == 2:
                with self.assertRaises(ValueError):
                    list(c.matched(iter(changed), iter(old), False))
            else:
                self.assertEqual(list(c.matched(iter(changed), iter(old), False)), changed)
        for changed in (new[:-1], new+["extra\n"]):
            with self.assertRaises(ValueError):
                list(c.matched(iter(changed), iter(old), True))

    def test_signed_changes(self):
        old = dict(cooling=2., cooling_law=1.5, blend_over_cooling=.5, residual_over_cooling=.25,
                   q=1., gravity=-1., alpha=-.5, weighted=2., transport=-3.)
        new = dict(old, cooling=1., cooling_law=1.25, blend_over_cooling=-.25,
                   residual_over_cooling=-.25, gravity=1., alpha=0., weighted=1., transport=-4.)
        delta = c.changes({"0-1": old}, {"0-1": new})
        self.assertEqual(delta["0-1"], dict(pressure_error=.5, blend_over_cooling=-.75,
                         residual_over_cooling=-.5, q=0., gravity=2., alpha=.5, weighted=-1., transport=-1.))
        with self.assertRaises(ValueError):
            c.changes({"0-1": old}, {"0-6": new})

    def test_failed_baseline(self):
        prior = dict(through=6, binary="a"*64, revision="b"*40, passed=False,
                     numerical=False, transport=None, cases={})
        for key, (_, mode, _) in c.CASES.items():
            windows = {s: dict(passed=mode == "axis" or s not in ("4-5", "5-6")) for s in c.SPANS}
            prior["cases"][key] = dict(passed=mode == "axis", windows=windows)
        self.assertEqual(len(c.baseline(prior, deepcopy(prior))["failed_windows"]), 16)
        replay = deepcopy(prior)
        window = replay["cases"]["g2-phase-256-6"]["windows"]["4-5"]
        window["passed"] = True
        with self.assertRaises(ValueError):
            c.baseline(prior, replay)
        with self.assertRaises(ValueError):
            c.baseline(replay, replay)
        window.update(passed=False, alpha=1.)
        with self.assertRaises(ValueError):
            c.baseline(prior, replay)


if __name__ == "__main__":
    unittest.main()
