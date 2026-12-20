"""Coverage and rejection checks for the combined continuation runner."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_continuations as review


class Continuations(unittest.TestCase):
    def test_inventory(self):
        recorded = review.BATCHES[:15]
        scalars, origins = review.plan(Path("."), 96, recorded)
        self.assertEqual(scalars[-1].name, "b01-cleaning-w96-20261220")
        self.assertEqual(origins[92].name, "b01-origins-w92-20261220")
        self.assertEqual(origins[96].name, "b01-origins-w96-20261220")
        for tags in (recorded[:-1], recorded[::-1], recorded[:2] + recorded[3:],
                     recorded[:2] + recorded[1:]):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                review.plan(Path("."), 96, tags)
        for end in (48, 86, 88, 92, 100):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                review.plan(Path("."), end, recorded)

    def test_saved_scalar_decision(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            (folder/"verification.json").write_text('{"intervals": 2}')
            with patch.object(review, "measure", return_value={"intervals": 1}):
                with self.assertRaisesRegex(ValueError, "final cleaning"):
                    review.check_scalars([folder], 52)

    def test_every_position_batch_uses_its_native_clocks(self):
        def replay(root, folders, paths, after, end):
            self.assertEqual(root, origins[end])
            self.assertEqual(folders, markers)
            self.assertEqual([i for i, _, _ in paths], list(range(end-3, end+1)))
            self.assertEqual(after, end-4)
            return {"through": end, "endpoints": 24}

        with TemporaryDirectory() as work:
            scalars, origins = review.plan(Path(work), 56, review.BATCHES[:5])
            markers = {n: Path(work)/str(n) for n in range(37, 57)}
            previous = dict.fromkeys(range(40, 56, 4))
            paths = [(n, None, None) for n in markers]
            for n, folder in origins.items():
                folder.mkdir()
                (folder/"verification.json").write_text(json.dumps({"through": n, "endpoints": 24}))
            with patch.object(review, "series", return_value=(markers, previous)), \
                    patch.object(review, "manifest", return_value=paths), \
                    patch.object(review, "review_paths", side_effect=replay):
                self.assertEqual(review.check_origins(scalars, origins, 56), 48)
                (origins[52]/"verification.json").write_text("{}")
                with self.assertRaisesRegex(ValueError, "position decision at W52"):
                    review.check_origins(scalars, origins, 56)
                paths.pop(1)
                with self.assertRaisesRegex(ValueError, "native coverage"):
                    review.check_origins(scalars, origins, 56)
                previous.pop(48)
                with self.assertRaisesRegex(ValueError, "scalar boundaries"):
                    review.check_origins(scalars, origins, 56)


if __name__ == "__main__":
    unittest.main()
