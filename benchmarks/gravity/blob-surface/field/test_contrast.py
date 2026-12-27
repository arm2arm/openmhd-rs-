"""Analytic controls for matched contrasts, with no numerical evolution."""
import unittest

import contrast as c


def fixture():
    cases = {}
    for key, (field, n, name) in c.inventory().items():
        sign, gravity = name.split("-")
        # Both signed initial spins undergo the same prescribed fractional change.
        d = (1/16 if gravity == "gravity" else -1/16) if field == "guide" else 0.
        value = d if n == 8 else -d
        metrics = dict.fromkeys(c.SCALARS, 0.)
        metrics.update(specific_angular_ratio=1+value, magnetic_ratio=1. if field == "guide" else None)
        cases[key] = dict(metrics=metrics, hydro=sign, initial=sign+field,
                          budget=dict(j0=1. if sign == "plus" else -1., measured=value,
                                      terms=dict(face=value, arm=0., body=0., mass=0.)))
    return cases


class Contrast(unittest.TestCase):
    def test_signed_contrasts(self):
        data = c.analyze(fixture())
        self.assertTrue(data["passed"])
        self.assertEqual(len(data["reflection"]), 8)
        self.assertEqual(len(data["guide_minus_zero"]), 8)
        for sign in c.SIGNS:
            self.assertEqual(data["direction"][sign+"-gravity"], [1, -1])
            self.assertEqual(data["direction"][sign+"-control"], [-1, 1])
            for n, change in [(8, 1/8), (16, -1/8)]:
                row = data["gravity_minus_control"][f"{n}-{sign}"]
                self.assertEqual(row["budget"]["measured"], change)
                self.assertEqual(row["budget"]["terms"]["face"], change)
                self.assertEqual(row["metrics"]["specific_angular_ratio"], change)

    def test_reject_crossed_pairs(self):
        for key in ("initial", "hydro"):
            cases = fixture()
            cases["zero-8-minus-control"][key] += "changed"
            with self.assertRaises(ValueError):
                c.analyze(cases)
        cases = fixture()
        cases.pop("guide-16-plus-control")
        with self.assertRaises(ValueError):
            c.analyze(cases)
        cases = fixture()
        cases["guide-16-plus-control"]["budget"]["terms"]["mass"] += 1e-5
        with self.assertRaises(ValueError):
            c.analyze(cases)

    def test_reflection_limit(self):
        cases = fixture()
        cases["zero-16-minus-control"]["metrics"]["polar_outward"] = c.LIMIT
        data = c.analyze(cases)
        self.assertFalse(data["passed"])
        self.assertFalse(data["reflection"]["zero-16-control"]["passed"])
        self.assertTrue(data["reflection"]["guide-16-control"]["passed"])
        cases["zero-16-minus-control"]["metrics"]["polar_outward"] = 0.
        # Opposing torques can leave the total unchanged.
        cases["zero-8-minus-gravity"]["budget"]["terms"].update(arm=-1., face=1.)
        self.assertFalse(c.analyze(cases)["passed"])

    def test_record_identity(self):
        raw = b'{"ok":true}\n'
        inputs = {"solver": "f"*64}
        args = ("zero", 16, "minus-gravity")
        job = dict(args=c.command(*args), inputs=inputs, cpu=1, threads=1, return_code=0,
                   memory="6Gi", resources=["x86_64", "1", "max 100000", "6442450944"],
                   trailing_lfs_removed=1, archived_sha256=c.digest(raw),
                   output_sha256=c.digest(raw+b"\n"))
        self.assertEqual(c.packet(job, raw, inputs, *args), {"ok": True})
        for changed in (dict(threads=2), dict(memory="1Gi"), dict(return_code=1),
                        dict(trailing_lfs_removed=0), dict(inputs={}), dict(archived_sha256="b"*64),
                        dict(args=c.command("guide", 16, "minus-gravity"))):
            with self.assertRaises(ValueError):
                c.packet(dict(job, **changed), raw, inputs, *args)


if __name__ == "__main__":
    unittest.main()
