"""Check the frozen matched-pair evidence without launching the native jobs."""

import gzip
import json
from pathlib import Path
import unittest

from oblique_wave import END
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT
from run_split_projection import OPENING, ROOT, sha
from split_projection import BOOST_LIMIT, CATALOG, MODES, OPERATORS, ORIGINAL_L1, PROTOCOL, WAVES


FILE = ROOT / "tests/reference/m2c_oblique_wave/split-projection-20261215/summary.json"


class ArchiveTests(unittest.TestCase):
    def test_registered_comparison(self):
        raw = FILE.read_bytes()
        self.assertEqual(sha(raw), "2729996b37bbefe2a7f5d6611545e9b2000c45debd3d645b6fb1b3d2570f3768")
        self.assertEqual(sha(gzip.decompress(OPENING.read_bytes())), CATALOG)
        data = json.loads(raw)
        self.assertEqual(data["source"], "0b5f630e7589ea88421a1cde7909000b3ebf71c8")
        self.assertEqual(data["catalog"], CATALOG)
        self.assertEqual(data["schema"], PROTOCOL)
        self.assertEqual(data["modes"], MODES)
        self.assertIs(data["passed"], True)
        self.assertIs(data["whole_C02"], False)
        self.assertEqual(data["steps_per_case"], 1)
        self.assertEqual(set(data["pairs"]), {f"{w}-{i}" for w in WAVES for i in range(3)})
        self.assertEqual(set(data["boosts"]), {f"{a}-{w}-{i}" for a in MODES for w in WAVES for i in (1, 2)})
        jobs, streams = set(), set()
        for p in data["pairs"].values():
            self.assertEqual((p["time"], p["first_tick"]), (END/32768, 4096))
            for arm in MODES:
                jobs.add(p[arm]["workflow"])
                streams.add(p[arm]["raw_sha256"])
            self.assertLessEqual(abs(p["original"]["initial"]["B_L1_over_amplitude"]-ORIGINAL_L1), LOCAL_LIMIT)
            self.assertEqual(p["original"]["initial"]["gas"], p["projected"]["initial"]["gas"])
            for step in ("initial", "final"):
                a, b = [p[arm][step] for arm in MODES]
                self.assertEqual(a["common_cells"], b["common_cells"])
                for row in (a, b):
                    self.assertGreater(min(row["minimum_pressure"], row["minimum_density"]), 0)
                    self.assertLessEqual(row["gas_budget"], BUDGET_LIMIT)
                    self.assertLessEqual(row["scaled_mean_drift"], MEAN_LIMIT)
                reduction = 1 - b["B_L1_over_amplitude"]/a["B_L1_over_amplitude"]
                self.assertGreater(reduction, 0)
                self.assertEqual(p[step+"_change"]["fractional_L1_reduction"], reduction)
                for k in OPERATORS:
                    diff = b["divergence_rms"][k]-a["divergence_rms"][k]
                    self.assertEqual(p[step+"_change"]["divergence_rms"][k], diff)
        self.assertEqual((len(jobs), len(streams)), (12, 12))
        for endpoints in data["boosts"].values():
            self.assertEqual(len(endpoints), 2)
            for s in endpoints:
                self.assertLessEqual(s["maximum_geometry"], LOCAL_LIMIT)
                self.assertLessEqual(s["maximum_normalized_L1"], BOOST_LIMIT)
                self.assertLessEqual(s["magnetic_L1"], BOOST_LIMIT)


if __name__ == "__main__":
    unittest.main()
