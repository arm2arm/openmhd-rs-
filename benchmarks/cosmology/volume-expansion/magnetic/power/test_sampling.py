import unittest

import sampling


class Sampling(unittest.TestCase):
    def test_inventory(self):
        text = f"LOAD nx=15 count=135 mass={sampling.MD/135}\nBODY"
        self.assertEqual(sampling.load_record(text, True), "BODY")
        for changed in [text.replace("135", "27"), text.replace("15 ", "3 "), "LOAD nx=15 count=135 mass=1\nBODY"]:
            with self.assertRaises(ValueError):
                sampling.load_record(changed, True)

    def test_reversal(self):
        self.assertTrue(sampling.improves([3, -2, 1], -4))
        for values in ([3, -2, 2], [1, -2, 1], [6, 5, 1]):
            self.assertFalse(sampling.improves(values, -4))


if __name__ == "__main__":
    unittest.main()
