"""Regression controls for the offline #104 and #105 review."""
import contextlib
import io
import unittest

import review_mhd_issues as review


class ReviewTests(unittest.TestCase):
    def test_published_results(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            review.main()
        self.assertEqual(out.getvalue().count("3/8 cap ladders passed"), 2)
        self.assertIn("Largest RMS width change 2.517 ppm in wave-travelling-8-rigid", out.getvalue())
        self.assertIn("5/5 reversals", out.getvalue())
        self.assertIn("8/8 passed", out.getvalue())
        self.assertEqual(out.getvalue().count(" 13/13, B L1"), 4)

    def test_floor_and_equality_belong_to_original_gate(self):
        self.assertTrue(review.ladder(1e-5, 1e-5))
        self.assertTrue(review.ladder(1e-8, 1e-7))
        self.assertFalse(review.ladder(1e-8, 1.01e-7))

    def test_wrong_bins_with_unchanged_pass_flag(self):
        data = review.read(review.WAVES / "issue-104-newton.json")
        data["records"]["wave-standing-8-fixed-0"]["clock"]["observed_populations"][0]["bins"][0] += 1
        with self.assertRaisesRegex(ValueError, "bins"):
            review.prescribed(data)

    def test_unmatched_clock(self):
        archive = review.read(review.WAVES / "issue-104-clocks.json.gz")
        case = archive["archived"]["9770fd00"]["cases"]["wave-standing-8-fixed-2"]
        case["interval_ends"].pop()
        with self.assertRaisesRegex(ValueError, "terminal clock"):
            review.accepted(case)

    def test_matched_comparison_requires_same_times(self):
        clocks = review.read(review.WAVES / "issue-104-clocks.json.gz")
        records = clocks["reana"]["records"]
        records["macro-standing-8-fixed-2"]["interval_ends"].pop()
        with self.assertRaisesRegex(ValueError, "common clock"):
            review.matched_clocks({"wave-standing-8-fixed"}, clocks["archived"]["9770fd00"],
                                  clocks["reana"])

    def test_tampered_measurements(self):
        key = "vortex-n64-fixed"
        limits = review.read(review.ROOT / review.FREEZE)["limits"]
        fixture = "periodic-orszag-tang-v1"
        gate = limits["accuracy"][fixture]
        binary = review.read(review.DRIFT / "outcome.json")["build"]["binary_sha256"]
        for change in ("field", "spectrum", "chart", "limit"):
            with self.subTest(change=change):
                row = review.read(review.DRIFT / (key + ".json.gz"))
                m = row["measurement"]
                if change == "field":
                    m["voronoi_to_finest_ct_l1"]["dens"] = float("nan")
                elif change == "spectrum":
                    m["common_grid"]["voronoi"]["resolved_spectrum"]["magnetic_energy_by_shell"][1] += 1
                elif change == "chart":
                    row["case"]["motion"] = "rigid-rest"
                else:
                    m["reference_accuracy"]["fields"]["limits"]["dens"] *= 2
                with self.assertRaises(ValueError):
                    review.endpoint(key, row, gate, limits["divergence"]["limits"][fixture], binary)


if __name__ == "__main__":
    unittest.main()
