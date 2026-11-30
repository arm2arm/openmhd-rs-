import unittest

from compare_donor_pilot import CASES, COMOVING, DIVERGENCE, FIXED, decide


class CompactPilotDecisionTests(unittest.TestCase):
    @staticmethod
    def inputs():
        rows = {}
        for i, key in enumerate(CASES):
            original = dict(uuid="original-" + str(i), passed=True, relative_l1=1., potential_l1=.8, gauge_error=0.)
            pilot = dict(uuid="pilot-" + str(i), passed=True, relative_l1=.7, potential_l1=.5, gauge_error=0.,
                         dimensional_rms=dict.fromkeys(DIVERGENCE, 1. / (1 + i)))
            rows[key] = dict(schema="openmhd-f01-compact-pair-v1", case=key, baseline=original, compact=pilot,
                             identical_discrete_endpoint=(key == COMOVING),
                             candidate=dict(source="pilot-source", protocol="driver", parent="build", binary="binary"))
        return rows

    def test_every_divergence_operator_must_fall_even_when_field_errors_improve(self):
        for name in DIVERGENCE:
            rows = self.inputs()
            self.assertTrue(decide(rows)["pilot_passed"])
            rows[FIXED[1]]["compact"]["dimensional_rms"][name] = rows[FIXED[0]]["compact"]["dimensional_rms"][name]
            result = decide(rows)
            self.assertFalse(result["pilot_passed"])
            self.assertEqual([k for k, v in result["checks"].items() if not v], ["fixed_refinement/" + name])

    def test_rigid_gauge_and_discrete_arrays_and_both_error_norms_are_required(self):
        for key, field in ((COMOVING, "gauge_error"), (FIXED[0], "relative_l1"), (FIXED[1], "potential_l1")):
            rows = self.inputs()
            rows[key]["compact"][field] = 2.
            self.assertFalse(decide(rows)["pilot_passed"])
        rows = self.inputs()
        rows[COMOVING]["identical_discrete_endpoint"] = False
        self.assertFalse(decide(rows)["pilot_passed"])

    def test_borrowed_workflow_or_mixed_binary_cannot_form_a_pilot(self):
        rows = self.inputs()
        rows[FIXED[1]]["compact"]["uuid"] = rows[FIXED[0]]["baseline"]["uuid"]
        with self.assertRaisesRegex(ValueError, "workflow identities"):
            decide(rows)
        rows = self.inputs()
        rows[COMOVING]["candidate"]["binary"] = "other"
        with self.assertRaisesRegex(ValueError, "one pilot release"):
            decide(rows)
