import unittest

from capture import CASES, command


class Capture(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(CASES), 6)
        for width in ("20", "40"):
            for grid in ("5", "7"):
                args = command(f"start-{width}-{grid}")
                self.assertEqual(args, ["./solver", grid, width, "10", "0.4", "1",
                                        "run", "0.1", "0.01", "--dust-flux"])
            args = command(f"saved-{width}-5")
            self.assertEqual(args[1:5], ["5", width, "10", "100.4"])
            with self.assertRaises(KeyError):
                command(f"saved-{width}-7")


if __name__ == "__main__":
    unittest.main()
