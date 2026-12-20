"""Check both manuscripts against the frozen timing series."""
from copy import deepcopy
import unittest
from xml.etree import ElementTree

import latency
import plot_latency


class Latency(unittest.TestCase):
    def test_tables_and_figure(self):
        main = (latency.HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
        companion = (latency.HERE.parents[1] / "paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md")
        for key, text in latency.tables().items():
            doc = main if key == "wave-latency" else companion.read_text(encoding="utf-8")
            parts = doc.split(f"<!-- {key} -->")
            self.assertEqual(len(parts), 3)
            self.assertEqual(parts[1], "\n"+text+"\n")
        graphic = plot_latency.render()
        self.assertEqual(graphic, plot_latency.FIGURE.read_text(encoding="utf-8"))
        self.assertEqual(ElementTree.fromstring(graphic).get("viewBox"), "0 0 1000 510")
        self.assertIn("](validation-latency.svg)", main)

    def test_recovery_is_a_separate_interval(self):
        points, events = latency.windows(latency.read("waves"), latency.read("recovery"))
        self.assertEqual(len(points), 51)
        self.assertEqual(sum(d-a for a, _, _, d in points[:-1]), 116858)
        self.assertEqual(events[3]-events[0], 361895)
        self.assertEqual(events[-1]-events[-2], 2017)
        self.assertEqual(sum(d-a for a, _, _, d in points) + events[3]-events[0],
                         events[-1]-points[0][0])

    def test_missing_or_premature_release(self):
        rows = latency.read("waves")
        recovery = latency.read("recovery")
        with self.assertRaisesRegex(ValueError, "census"):
            latency.windows(rows[1:], recovery)
        late = deepcopy(rows)
        late[0]["standing_verified_utc"] = late[1]["next_release_utc"]
        with self.assertRaisesRegex(ValueError, "review"):
            latency.windows(late, recovery)
        rows[-1]["released_utc"] = recovery[0]["time_utc"]
        with self.assertRaisesRegex(ValueError, "identity"):
            latency.windows(rows, recovery)

    def test_pr_heads_and_elapsed_time(self):
        rows = latency.read("reviews")
        self.assertEqual(len(set(r["head"] for r in rows)), 60)
        self.assertEqual(sum(bool(r["mpi_run"]) for r in rows), 47)
        batch = [latency.seconds(r["merged_utc"]) for r in rows[39:59]]
        self.assertEqual(max(batch) - min(batch), 731)
        duplicate = deepcopy(rows)
        duplicate[1]["serial_run"] = rows[0]["serial_run"]
        with self.assertRaisesRegex(ValueError, "workflow run"):
            latency.ci_table(duplicate)
        rows[0]["green_utc"] = rows[0]["opened_utc"]
        with self.assertRaisesRegex(ValueError, "chronology"):
            latency.ci_table(rows)

    def test_mixed_and_equal_runs_are_distinct(self):
        gas = latency.read("gas")
        gas[-1]["clock"] = "equal"
        with self.assertRaisesRegex(ValueError, "gas census"):
            latency.supplemental(latency.read("reviews"), gas, latency.read("assistant"))


if __name__ == "__main__":
    unittest.main()
