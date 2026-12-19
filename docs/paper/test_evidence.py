"""Regression cases for the evidence presented in the two paper drafts."""
import unittest

import evidence as e
import history


class PaperTest(unittest.TestCase):
    def test_published_tables_and_archived_trials(self):
        e.verify(e.read(e.HERE / "history.json"))

    def test_changed_resume_layout(self):
        expected = "| 8 × 2 | 96 × 1 | Serial per rank |"
        wrong = expected.replace("96 × 1", "8 × 2")
        with self.assertRaisesRegex(ValueError, "restart"):
            e.check_table("<!-- restart -->\n" + wrong + "\n<!-- restart -->", "restart", expected)

    def test_cross_layout_abstract(self):
        article = (e.HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
        table = article.split("<!-- restart -->")[1].strip()
        with self.assertRaisesRegex(ValueError, "abstract restart"):
            e.check_abstract(article.replace("fixed 96 MPI ranks", "fixed 8 MPI ranks"), table)

    def test_missing_replicate(self):
        # Even if the remaining two medians agree, both triples are required.
        data = {f"{m}{n}-{i}": dict(wall=2, restart=1, traffic=200)
                for n in (8, 96) for m in ("old", "collective") for i in range(1, 4)}
        del data["collective96-3"]
        with self.assertRaisesRegex(ValueError, "replicate"):
            e.restart(data)

    def test_changed_acceptance(self):
        m1 = e.read(e.REF / "m1_final_acceptance/acceptance.json")
        m1["configuration"]["accelerated_projection"] = True
        with self.assertRaisesRegex(ValueError, "M1 scope"):
            e.scope(m1, e.read(e.REF / "m2a_static_geometry/acceptance.json"))

    def test_gapped_levels(self):
        summary = e.read(e.WAVE / "summary.json")
        summary["levels"].pop(1)
        with self.assertRaisesRegex(ValueError, "level"):
            e.helix(summary, e.read(e.WAVE / "results.json")["cases"])

    def test_bad_field_value(self):
        cases = e.read(e.WAVE / "results.json")["cases"]
        cases["p04013e-n32-s64"]["metrics"]["relative_l1"]["final"] = 0.00001
        with self.assertRaisesRegex(ValueError, "wave run"):
            e.helix(e.read(e.WAVE / "summary.json"), cases)

    def test_broken_encounter_continuation(self):
        last = e.read(e.PAIR / "continuation.json")
        last["frame_sha256"][0] = "0"*64
        with self.assertRaisesRegex(ValueError, "frame seam"):
            e.encounter(e.read(e.PAIR / "review.json"), last)

    def test_half_open_windows(self):
        self.assertEqual(history.pair_counts([9, 10, 12, 14, 15, 20], 15, 5), [3, 1])

    def test_shifted_intervention(self):
        events = [[ts, phrase] for ts, (_, phrase) in history.EVENTS.items()]
        events[0][0] = "2026-11-08 11:24:48"
        with self.assertRaisesRegex(ValueError, "timestamp"):
            history.reduce_history(events, [], [])

    def test_stale_history(self):
        saved = e.read(e.HERE / "history.json")
        saved["daily"]["2026-11-05"][0] += 1
        with self.assertRaisesRegex(ValueError, "history digest"):
            e.activity(saved)


if __name__ == "__main__":
    unittest.main()
