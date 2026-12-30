"""Small control and decision integrity checks for the independent reader."""
import unittest

from comparison import control, opening


class Check(unittest.TestCase):
    def test_control(self):
        raw = "RIM 4 5 6 7 110\nFLUX 6 2 0.1 a\nCHECK 0\nCOUPLED {}\nh  coupled.bin.xz"
        self.assertEqual(control(raw), control(raw.replace("110", "112")))
        for x in ("6 7", "0.1 a", "CHECK 0", "{}", "h "):
            self.assertNotEqual(control(raw), control(raw.replace(x, "wrong")))

    def test_mask(self):
        row = dict(step=11, digest="frame", field=dict(digest="field"))
        archive = dict(step=11, frame="frame", selected=6, marked=1, geometric=6, both=2,
                       digest="decision")
        stage = dict(selected=6, marked=1, marks="decision", field="field")
        opening(row, archive, stage, 6)
        for key in ("selected", "marked", "marks", "field"):
            with self.assertRaisesRegex(ValueError, "opening mask"):
                opening(row, archive, dict(stage, **{key: "changed"}), 6)
