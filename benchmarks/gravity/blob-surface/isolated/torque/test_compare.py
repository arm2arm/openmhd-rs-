"""Receipt integrity and signed comparison controls for the torque experiment."""
from hashlib import sha256
import unittest

import compare as c


def pair_fixture():
    cases = {}
    for key, (seed, spin, n) in c.inventory().items():
        sign = 1. if spin == "plus" else -1.
        gain = 1/n if seed == "guide" else 0.
        metrics = dict.fromkeys(c.contrast.SCALARS, 0.)
        metrics.update(specific_angular_ratio=1+gain, magnetic_ratio=1. if seed == "guide" else None)
        parts = {p: dict.fromkeys(c.TERMS, 0.) for p in c.PARTS}
        parts["polar"]["tension"] = -sign*gain
        parts["arm"]["advection"] = 2*sign*gain
        terms = dict.fromkeys(c.TERMS, 0.)
        terms.update(tension=-gain, advection=2*gain, body=0., mass=0.)
        split = dict(terms=terms, measured=gain, integrated=parts, scale=sign)
        cases[key] = dict(split=split, metrics=metrics, hydro=spin, initial=seed+spin, energy_defect=1/n,
                          budget=dict(j0=sign, measured=gain, terms=dict(face=-gain, arm=2*gain)))
    return cases


class TorqueComparison(unittest.TestCase):
    def test_spin_field_pairs(self):
        result = c.analyze(pair_fixture())
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["reflection"]), 4)
        self.assertEqual(len(result["guide_minus_zero"]), 4)
        for spin in c.pairs.SIGNS:
            row = result["guide_minus_zero"][spin+"-8"]
            self.assertEqual(row["measured"], 1/8)
            self.assertEqual(row["walls"]["polar"]["tension"], -1/8)
            self.assertEqual(row["terms"]["advection"], 1/4)
            self.assertEqual(result["fine_minus_coarse"]["guide-"+spin]["measured"], -1/16)

    def test_missing_and_mixed(self):
        cases = pair_fixture()
        cases.pop("guide-plus-8")
        self.assertRaises(ValueError, c.analyze, cases)
        cases = pair_fixture()
        cases["zero-minus-16"]["hydro"] = "plus"
        self.assertRaises(ValueError, c.analyze, cases)

    def test_reflection_and_walls(self):
        cases = pair_fixture()
        cases["guide-minus-8"]["metrics"]["inward"] = .01
        self.assertFalse(c.analyze(cases)["passed"])
        cases["guide-minus-8"]["split"]["integrated"]["polar"]["tension"] = 0.
        self.assertRaises(ValueError, c.analyze, cases)

    def test_required_native_matches(self):
        before = {k: "a"*64 for k in (*c.NATIVE, "initial_sha256", "initial_hydro_sha256")}
        now = dict(before, momentum_sha256="b"*64)
        c.prior_identity(now, before, 32)
        for key in c.NATIVE:
            changed = dict(now, **{key: "c"*64})
            self.assertRaises(ValueError, c.prior_identity, changed, before, 32)
            c.prior_identity(changed, before, 64)
        self.assertRaises(ValueError, c.prior_identity, dict(now, initial_sha256="f"*64), before, 64)
        self.assertRaises(ValueError, c.prior_identity, dict(now, momentum_sha256="absent"), before, 32)

    def test_workflow_identity(self):
        args = ("guide", "plus", 8, 32)
        raw = b"{}\n"
        job = dict(args=c.command(*args), inputs={}, resources=["x86_64", "1", "6442450944"],
                   return_code=0, cpu=1, threads=1, memory="6Gi", name="om26-tq27a-guide-plus-8.1",
                   group="tq27a", archived_sha256=sha256(raw).hexdigest(),
                   trailing_lfs_removed=0, output_sha256=sha256(raw).hexdigest())
        self.assertEqual(c.packet(job, raw, {}, args), {})
        for changes in (dict(cpu=2), dict(group="tq27b"), dict(inputs={"solver": "other"}),
                        dict(memory="1Gi"), dict(return_code=1), dict(name=job["name"]+"1")):
            self.assertRaises(ValueError, c.packet, dict(job, **changes), raw, {}, args)
        self.assertRaises(ValueError, c.packet, job, raw+b" ", {}, args)

    def test_budget_replay(self):
        def state(m, z):
            return dict(mass=m, lz=z, angular=[0, 0, z], conserved=[m], specific_lz=z/m)
        core = dict(initial=state(1, 1), final=state(1, 1), body=[0], surface=[0],
                    inward=[0], outward=[0], face_torque=[0]*3, arm_torque=[0]*3, body_torque=[0]*3)
        stages = {s: dict(branches={"star_l": 49152}, omega={"star_l": [1., 1.]}, max_rate_error=0.,
                          integrated={p: dict.fromkeys(c.TERMS, 0.) for p in c.PARTS}) for s in c.STAGES}
        split = c.torque.reconcile(stages, dict(opening=0., closing=0.), core)
        c.audit_split(split, core, "zero", 8, 32)
        self.assertRaises(ValueError, c.audit_split, split, core, "zero", 8, 64)
        stages["old"]["omega"]["star_l"][0] = 0.
        self.assertRaises(ValueError, c.audit_split, split, core, "zero", 8, 32)
        stages["old"]["omega"]["star_l"][0] = 1.
        split["terms"]["mass"] = .125
        self.assertRaises(ValueError, c.audit_split, split, core, "zero", 8, 32)


if __name__ == "__main__":
    unittest.main()
