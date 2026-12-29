"""Small controls for the post-1024 front and sampling decision."""
import unittest

import resolution as study


def front(faces, n=2048):
    frames = {label: dict(radius=f/n if f else None, supported=bool(f), reasons=[] if f else ["missing"],
                          in_core=(f/n <= .075) if f else None)
              for label, f in zip(("75", "80", "85"), faces)}
    return dict(dr=1/n, detected=all(faces), frames=frames)


def pair():
    return dict(front_ok=True, profiles_ok=True,
                profiles={label: dict(regions={k: dict(rho=.001, vr=.002, u=.003)
                                               for k in ("full", "resolved")})
                          for label in ("80", "125")})


class Resolution(unittest.TestCase):
    def test_resolution_matrix(self):
        for end in (20, 125):
            rows = list(study.names(end).values())
            self.assertEqual(len(rows), 5)
            self.assertEqual(rows[0], (1024, "0.025", 1, 2, 6, end))
            self.assertEqual(study.r.command(rows[1]),
                             ["timeout", "1800", "./solver", "2048", "0.025", "1", "2", "6", str(end)])
            self.assertEqual([x[2:5] for x in rows[1:]], [(1, 2, 6), (2, 2, 6), (1, 3, 6), (1, 2, 7)])
            self.assertTrue(all(x[:2] == (2048, "0.025") and x[-1] == end for x in rows[1:]))
        with self.assertRaises(ValueError):
            study.names(80)

    def test_resolution_shift(self):
        coarse = front([127, 150, 175], 1024)
        fine = front([255, 300, 349])
        report = study.decision(pair(), coarse, fine)
        self.assertTrue(report["middle_only"] and report["three_time"])
        rows = report["locations"]
        self.assertEqual([rows[t]["signed_fine_faces"] for t in ("75", "80", "85")], [1, 0, -1])
        self.assertEqual(rows["75"]["radius_change"], 1/255)
        report = study.decision(pair(), coarse, front([256, 300, 349]))
        self.assertTrue(report["middle_only"])
        self.assertFalse(report["three_time"])
        self.assertEqual(report["missed"], ["75.radius_change"])

    def test_resolution_boundary(self):
        # One face at the reference radius is exactly 0.5%, two at 400
        # are exactly 0.5% even though the sampling budget then passes.
        left, right = front([200, 300, 402]), front([200, 300, 400])
        report = study.decision(pair(), left, right)
        self.assertEqual(report["missed"], ["75.face_fraction", "85.radius_change"])
        self.assertTrue(report["middle_only"])
        self.assertFalse(report["three_time"])
        old = pair()
        old["profiles"]["125"]["regions"]["resolved"]["u"] = .01
        old["profiles_ok"] = False
        a = front([255, 300, 350])
        report = study.decision(old, a, a)
        self.assertEqual(report["missed"], ["125.resolved.u"])
        self.assertTrue(report["three_time_front_ok"])
        self.assertFalse(report["middle_only"] or report["three_time"])

    def test_resolution_support(self):
        a = front([255, 300, 350])
        b = front([None, 300, 350])
        row = study.locations(a, b)["75"]
        self.assertIsNone(row["signed_fine_faces"])
        self.assertFalse(row["passed"])
        self.assertIn("right_supported", row["missed"])
        b = front([255, 300, 350])
        a["frames"]["75"]["in_core"] = True
        b["frames"]["85"]["reasons"] = ["no_entropy_rise"]
        self.assertEqual(study.decision(pair(), a, b)["missed"],
                         ["75.left_outside_core", "85.right_supported"])
        b["detected"] = False
        self.assertIn("right_detected", study.locations(a, b)["80"]["missed"])


if __name__ == "__main__":
    unittest.main()
