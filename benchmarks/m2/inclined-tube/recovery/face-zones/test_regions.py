"""Small controls for archived face masks and signed interventions."""
import unittest
from regions import census, control, differences, inventory


class Regional(unittest.TestCase):
    def test_faces(self):
        for n in (16, 32):
            a, b, c, d = census(n)
            self.assertEqual(a+b+c+d, 6*n**3)
            text = f"FACES {a} {b} {c} {d} {c}\nDISTINCT 0 1 1\nDISTINCT 1 1 1"
            inventory(text, [a, b, c, d], "rim")
            with self.assertRaisesRegex(ValueError, "census"):
                inventory(text, [a, b, c, d], "outer")
            with self.assertRaisesRegex(ValueError, "distinct"):
                inventory(text.replace("0 1 1", f"0 1 {c+1}"), [a, b, c, d], "rim")

    def test_archive(self):
        saved = "STATE initial\n" + "RULE local x\n"*8 + "ZONE drift x\n"*8
        control(saved + "RULE partial y\n", saved)
        with self.assertRaisesRegex(ValueError, "archived controls"):
            control(saved.replace("local x", "local y"), saved)

    def test_interaction(self):
        data = differences(dict(local=-5., drift=1., core=-3., exterior=-2., rim=-7., outer=-1.))
        self.assertEqual(data["effects"]["drift"], 6.)
        self.assertEqual(data["rim_exterior"], 3.)
        self.assertEqual(data["core_outer"], 0.)
