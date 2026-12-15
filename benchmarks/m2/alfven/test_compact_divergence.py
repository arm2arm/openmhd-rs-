"""Check geometry signs and the recorded sampled-wave divergence decomposition."""

import hashlib
import json
import unittest

from compact_divergence import ARCHIVE, DIGEST, LIMIT, area, measure


class FaceControl(unittest.TestCase):
    def test_outward_area_and_translation(self):
        points = [(2, 1, 0), (3, 1, 0), (3, 4, 0), (2, 4, 0)]
        self.assertEqual(area(points), (0., 0., 3.))
        self.assertEqual(area(points[::-1]), (0., 0., -3.))
        with self.assertRaisesRegex(ValueError, "short polygon"):
            area(points[:2])

    def test_bound_and_complete(self):
        raw = ARCHIVE.with_name("arithmetic-face.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "e7a4eeae9c9ba73c5223bdb1f517fa2e33dfc34cece5bd9699f114f7246af85a")
        checks, native = json.loads(raw), json.loads(ARCHIVE.read_bytes())
        self.assertEqual(checks["summary_sha256"], DIGEST)
        self.assertEqual(set(checks["results"]), {f"{arm}-{key}" for arm in native["modes"]
                                                  for key in native["pairs"]})
        for key, pair in native["pairs"].items():
            for step in ("initial", "final"):
                for arm in native["modes"]:
                    r = checks["results"][f"{arm}-{key}"][step]
                    self.assertEqual(r["cells"], 512)
                    self.assertLessEqual(r["max_cell_error"], LIMIT)
                    self.assertLessEqual(r["square_error"], LIMIT)
                    self.assertLessEqual(abs(r["native"]-pair[arm][step]["divergence_rms"]["face_mean"]), LIMIT)
                    self.assertLessEqual(abs(r["native"]**2-r["analytic"]**2-r["residual"]**2-r["twice_cross"]), LIMIT)
                old, new = [checks["results"][f"{arm}-{key}"][step] for arm in ("projected", "compact")]
                self.assertEqual(old["analytic"], new["analytic"])
                self.assertGreater(new["native"], old["native"])
                self.assertLess(new["residual"], old["residual"])
            with self.assertRaisesRegex(ValueError, "digest"):
                measure(b"", pair["compact"])


if __name__ == "__main__":
    unittest.main()
