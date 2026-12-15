"""Exercise resident catalogue accounting before the two-node run."""
import unittest
from compact_run import geometry


class LocalInventory(unittest.TestCase):
    def measure(self, tag, body):
        result = dict(prediction_bytes=100)
        reports = [{"diagnostics": [f"LLOYD {i} 1 {body}"]} for i in range(4)]
        geometry(tag, {"ranks": 4, "reports": reports}, [1], result)
        return result

    def test_partition(self):
        full = self.measure("owners", "128 900 900 0 0")
        local = self.measure("local", "32 400 900 72 64000")
        self.assertEqual(full["prediction_bytes"], 100)
        self.assertEqual(local["prediction_bytes"], 256100)
        self.assertEqual(local["global_faces"], full["global_faces"])
        self.assertEqual(sum(local["resident_cells"]), 128)

    def test_false_locality(self):
        for row in ("128 400 900 72 64000", "32 900 900 72 64000", "32 400 900 97 64000",
                    "32 400 900 72 1000", "32 200 900 72 64000", "32 451 900 72 64000"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.measure("local", row)


if __name__ == "__main__":
    unittest.main()
