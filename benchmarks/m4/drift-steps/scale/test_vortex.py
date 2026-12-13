"""Negative controls on the reduced 64³ vortex evidence."""
import copy
import gzip
import json
import unittest

import numpy as np

from review_vortex import ARCHIVE, C03, DATA, FIXTURE, clocks, compare


class EndpointChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prefix = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
        cls.gate = json.loads((C03/"freeze_v1.json").read_bytes())["limits"]["accuracy"][FIXTURE]

    def test_clock_corruption(self):
        for frame, pre in self.prefix.items():
            folder = DATA / frame
            saved = json.loads(gzip.decompress((folder/"clocks.json.gz").read_bytes()))
            report = json.loads((folder/"comparison.json").read_bytes())
            for change in ("parent", "missing", "terminal"):
                with self.subTest(frame=frame, change=change):
                    trial = copy.deepcopy(saved)
                    if change == "parent":
                        trial["progress"]["segments"][1]["parent"] = "0"*64
                    elif change == "missing":
                        del trial["records"][1]
                    else:
                        trial["records"][-1]["events"] = ""
                    with self.assertRaises(ValueError):
                        clocks(frame, pre, trial, report)

    def test_accuracy_corruption(self):
        for frame in self.prefix:
            folder = DATA / frame
            report = json.loads((folder/"comparison.json").read_bytes())
            with np.load(folder/"grids.npz", allow_pickle=False) as archive:
                grid = dict(archive)
            for change in ("spectrum", "limit", "grid", "volume"):
                with self.subTest(frame=frame, change=change):
                    altered = copy.deepcopy(report)
                    fields = dict(grid)
                    if change == "spectrum":
                        altered["local_global"]["spectrum"]["value"] += 0.01
                    elif change == "limit":
                        altered["local_ct"]["dens"]["limit"] = 1.
                    elif change == "volume":
                        altered["local_coverage"]["exact_source_and_target_volume"] = False
                    else:
                        fields["local"] = grid["local"].copy()
                        fields["local"][0, 0, 0, 6] += 1.
                    with self.assertRaises(ValueError):
                        compare(fields, altered, self.gate)


if __name__ == "__main__":
    unittest.main()
