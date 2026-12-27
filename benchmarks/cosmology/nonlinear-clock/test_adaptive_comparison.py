"""Small standard-library controls for the C1 full-history comparison."""
import hashlib
import unittest

from adaptive_comparison import CASES, CONTROLS, EPOCHS, MODES, PAIRS, signed, snapshot_pin, summarize
from matched_box_metrics import compare_power_statistics


def records():
    def row(binding, final):
        a, b, policy = binding
        haloes = None
        if final and policy != "gadget_force":
            haloes = {k: dict(resolved=True, passed=True) for k in ("128", "256")}
        return dict(candidate=a, reference=b, policy=policy, haloes=haloes,
                    power=[dict(modes=n, resolved=True, passed=True) for n in MODES])

    return [dict(scale_factor=a, snapshots=dict.fromkeys(CASES),
                 pairs={k: row(v, a == 1) for k, v in PAIRS.items()},
                 archived_controls={k: row(v, a == 1) for k, v in CONTROLS.items()})
            for a in EPOCHS]


class AdaptiveComparison(unittest.TestCase):
    def test_reference_and_signed_power(self):
        def band(c, r):
            # In-phase amplitudes, unit Poisson floor.
            return signed(compare_power_statistics(
                112, c, r, (c*r)**0.5, 1.,
                dict(min_independent_modes=12, min_reference_to_poisson_ratio=4.),
                dict(relative_power_limit=.01, coherence_min=.999)))

        self.assertAlmostEqual(band(99.5, 100.)["signed_difference"], -.005)
        self.assertTrue(band(99.5, 100.)["passed"])
        self.assertFalse(band(102., 100.)["passed"])
        self.assertIsNone(band(1., 0.)["signed_difference"])
        rows = records()
        self.assertTrue(summarize(rows)["passed"])
        # Exactly four times shot noise is unresolved, even for an identical field.
        rows[0]["pairs"]["matched"]["power"][0] = band(4., 4.)
        report = summarize(rows)
        self.assertFalse(report["passed"])
        self.assertEqual(report["comparisons"]["matched"]["passing_bands"], 11)

    def test_missing_inventories(self):
        for remove in (
            lambda e: e.pop(),
            lambda e: e[0]["snapshots"].pop("fine"),
            lambda e: e[0]["pairs"].clear(),
            lambda e: e[1]["archived_controls"].pop("gadget_force"),
            lambda e: e[1]["pairs"]["fine_joint"]["power"].clear(),
            lambda e: e[1]["pairs"]["matched"].update(reference="coarse"),
            lambda e: e[2]["pairs"]["mesh_joint"]["haloes"].pop("128"),
            lambda e: e[2]["pairs"]["local_joint"]["haloes"].clear(),
        ):
            rows = records()
            remove(rows)
            with self.assertRaises(ValueError):
                summarize(rows)

    def test_mesh_halo_is_diagnostic(self):
        rows = records()
        rows[-1]["pairs"]["mesh_joint"]["haloes"]["128"]["passed"] = False
        report = summarize(rows)
        self.assertFalse(report["comparisons"]["mesh_joint"]["haloes_passed"])
        self.assertTrue(report["passed"])
        for category, case in (("pairs", "coarse_local"), ("pairs", "matched"),
                               ("archived_controls", "gadget_time")):
            rows = records()
            rows[-1][category][case]["haloes"]["256"]["passed"] = False
            self.assertFalse(summarize(rows)["passed"])
        rows = records()
        rows[0]["archived_controls"]["gadget_force"]["power"][0]["passed"] = False
        self.assertFalse(summarize(rows)["passed"])

    def test_case_and_digest_binding(self):
        body = b"one snapshot"
        digest = hashlib.sha256(body).hexdigest()
        receipt = dict(case="coarse", files={"particles-0001.csv": digest,
                                             "particles-0002.csv": "0"*64})
        self.assertEqual(snapshot_pin(receipt, "coarse", 1, body), digest)
        for args in (("local", 1, body), ("coarse", 2, body), ("coarse", 1, body+b"x")):
            with self.assertRaises(ValueError):
                snapshot_pin(receipt, *args)


if __name__ == "__main__":
    unittest.main()
