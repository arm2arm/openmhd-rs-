"""Algebra and identity controls for isolated gravity work comparisons."""
import unittest

import pairs as p


def fixture():
    cases = {}
    for k, (rule, seed, sign, n) in p.inventory().items():
        delta = (1/16 if rule == "face" else -1/16) if seed == "guide" else 0.
        metrics = dict.fromkeys(p.contrast.SCALARS, 0.)
        metrics.update(specific_angular_ratio=1+delta, magnetic_ratio=1. if seed == "guide" else None)
        cases[k] = dict(metrics=metrics, initial=seed+sign, hydro=sign,
                        energy=dict(initial_gas=1., initial_u=-2., last_defect=0. if rule == "face" else -1/8),
                        thermal=dict(change=delta), budget=dict(j0=1. if sign == "plus" else -1.,
                        measured=delta, terms=dict(face=delta, arm=0., body=0., mass=0.)))
    return cases


class Pairs(unittest.TestCase):
    def test_isolated_differences(self):
        data = p.analyze(fixture())
        self.assertTrue(data["passed"])
        self.assertEqual(len(data["reflection"]), 8)
        self.assertEqual(len(data["guide_minus_zero"]), 8)
        self.assertEqual(len(data["face_minus_kinetic"]), 8)
        for n in p.GRIDS:
            for sign in p.SIGNS:
                w = data["face_minus_kinetic"][f"guide-{sign}-{n}"]
                self.assertEqual(w["budget"]["measured"], 1/8)
                self.assertEqual(w["abs_energy_error_change"], -1/8)
                self.assertEqual(w["entropy_change"], 1/8)
                for rule, value in (("face", 1/16), ("kinetic", -1/16)):
                    c = data["guide_minus_zero"][f"{rule}-{sign}-{n}"]
                    self.assertEqual(c["metrics"]["specific_angular_ratio"], value)

    def test_isolated_matching(self):
        for key in ("initial", "hydro"):
            cases = fixture()
            cases["face-guide-minus-16"][key] += "changed"
            with self.assertRaises(ValueError):
                p.analyze(cases)
        cases = fixture()
        cases["kinetic-zero-minus-8"]["energy"]["initial_u"] += .01
        with self.assertRaises(ValueError):
            p.analyze(cases)
        cases = fixture()
        cases.pop("face-guide-plus-8")
        with self.assertRaises(ValueError):
            p.analyze(cases)

    def test_isolated_reflection(self):
        cases = fixture()
        cases["face-zero-minus-8"]["metrics"]["polar_outward"] = p.contrast.LIMIT
        data = p.analyze(cases)
        self.assertFalse(data["passed"])
        self.assertFalse(data["reflection"]["face-zero-8"]["passed"])
        self.assertTrue(data["reflection"]["kinetic-zero-8"]["passed"])
        cases = fixture()
        cases["kinetic-zero-plus-8"]["budget"]["terms"].update(arm=-1., face=1.)
        self.assertFalse(p.analyze(cases)["passed"])

    def test_isolated_command(self):
        args = ("kinetic", "zero", "minus", 16)
        raw = b'{"ok":true}\n'
        inputs = {"solver": "f"*64}
        job = dict(args=p.command(*args), inputs=inputs, cpu=1, threads=1, return_code=0,
                   memory="6Gi", resources=["x86_64", "1", "max 100000", "6442450944"],
                   trailing_lfs_removed=1, archived_sha256=p.sha256(raw).hexdigest(),
                   output_sha256=p.sha256(raw+b"\n").hexdigest())
        self.assertEqual(p.packet(job, raw, inputs, args), {"ok": True})
        for key, value in (("args", p.command("face", *args[1:])), ("inputs", {}),
                           ("trailing_lfs_removed", 0), ("return_code", 1), ("threads", 2)):
            with self.assertRaises(ValueError):
                p.packet(dict(job, **{key: value}), raw, inputs, args)
        self.assertFalse(p.finite({"value": [float("nan")]}))


if __name__ == "__main__":
    unittest.main()
