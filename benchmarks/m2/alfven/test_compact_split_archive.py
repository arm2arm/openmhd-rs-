"""Audit the recorded compact comparison and keep all divergence changes visible."""

import json
import unittest

from compact_split import EXPECTED, MODES, PROTOCOL, ROOT, WIDTHS, check_baseline, reference
from evolution_inputs import sha
from oblique_wave import END
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT
from split_projection import BOOST_LIMIT, CATALOG, OPERATORS, WAVES
from verify_split_symbol import LIMIT, SUMMARY


FILE = ROOT / "tests/reference/m2c_oblique_wave/compact-split-20261215/summary.json"


class CompactArchiveTests(unittest.TestCase):
    def test_complete_comparison(self):
        raw = FILE.read_bytes()
        self.assertEqual(sha(raw), "caa4459cc42eb5c6fb2b7c163ffa950124909dd570421c56d7cec7f7565b5407")
        data = json.loads(raw)
        self.assertEqual(data["source"], "1530b306e4c3e7509d749113070abf39bc2bbb14")
        self.assertEqual(data["binary"], "d3b71486524159d49efe9f799726a17f65171d45f27274406fc0571255141c47")
        self.assertEqual(data["baseline_sha256"], SUMMARY)
        self.assertEqual(data["catalog"], CATALOG)
        self.assertEqual(data["schema"], PROTOCOL)
        self.assertEqual(data["modes"], MODES)
        self.assertEqual(data["widths"], {k: float(v) for k, v in WIDTHS.items()})
        self.assertEqual(data["predicted_L1"], EXPECTED)
        self.assertIs(data["passed"], True)
        self.assertIs(data["whole_C02"], False)
        self.assertEqual(data["steps_per_case"], 1)
        self.assertEqual(set(data["pairs"]), {f"{w}-{i}" for w in WAVES for i in range(3)})
        self.assertEqual(set(data["boosts"]), {f"{a}-{w}-{i}" for a in MODES for w in WAVES for i in (1, 2)})
        jobs, streams, increases = set(), set(), []
        archived = reference()
        for key, pair in data["pairs"].items():
            check_baseline(pair["projected"], archived[key]["projected"])
            self.assertEqual((pair["time"], pair["first_tick"]), (END/32768, 4096))
            for arm in MODES:
                jobs.add(pair[arm]["workflow"])
                streams.add(pair[arm]["raw_sha256"])
                opening = pair[arm]["initial"]
                self.assertLessEqual(abs(opening["B_L1_over_amplitude"]-EXPECTED[arm]), LIMIT)
                self.assertEqual(set(opening["symbol_max_abs"]), {"potential", "magnetic", "target"})
                self.assertLessEqual(max(opening["symbol_max_abs"].values()), LIMIT)
            self.assertEqual(pair["projected"]["initial"]["gas"], pair["compact"]["initial"]["gas"])
            for step in ("initial", "final"):
                a, b = [pair[arm][step] for arm in MODES]
                self.assertEqual(a["common_cells"], b["common_cells"])
                for row in (a, b):
                    self.assertGreater(min(row["minimum_pressure"], row["minimum_density"]), 0)
                    self.assertLessEqual(row["gas_budget"], BUDGET_LIMIT)
                    self.assertLessEqual(row["scaled_mean_drift"], MEAN_LIMIT)
                    self.assertEqual(set(row["divergence_rms"]), set(OPERATORS))
                reduction = 1 - b["B_L1_over_amplitude"]/a["B_L1_over_amplitude"]
                self.assertGreater(reduction, 0)
                self.assertEqual(pair[step+"_change"]["fractional_L1_reduction"], reduction)
                for k in OPERATORS:
                    diff = b["divergence_rms"][k]-a["divergence_rms"][k]
                    self.assertEqual(pair[step+"_change"]["divergence_rms"][k], diff)
                    if diff > 0:
                        increases.append([key, step, k])
        self.assertEqual(increases, data["divergence_increases"])
        self.assertEqual((len(jobs), len(streams)), (12, 12))
        for endpoints in data["boosts"].values():
            self.assertEqual(len(endpoints), 2)
            for s in endpoints:
                self.assertLessEqual(s["maximum_geometry"], LOCAL_LIMIT)
                self.assertLessEqual(s["maximum_normalized_L1"], BOOST_LIMIT)
                self.assertLessEqual(s["magnetic_L1"], BOOST_LIMIT)


if __name__ == "__main__":
    unittest.main()
