"""Synthetic ledgers only. No driver or historical archive required."""

import math
import unittest

import audit


def fixture():
    # The predictor reverses a reflected mass flux. Heun transports exactly
    # one quarter as much as Euler. Momentum and total energy stay fixed.
    n, dt = 4, 0.25
    m = audit.MEAN / n
    energy = audit.K0 * audit.MEAN ** audit.GAMMA / (n * (audit.GAMMA - 1))
    states = [[(m * (1 + sign * fraction), 0., 0., 0., energy)
               for sign in (-1, 1, 1, -1)] for fraction in (0., 1 / 64, 1 / 256)]
    faces = [[(factor * sign * m / 16, 0., 0., 0., 0.) for sign in (1, 0, -1, 0)]
             for factor in (1., -0.5, dt, dt / 4)]
    rows = [{}, {"tau": dt, "mass_transport": m / 128}]
    for row, stage in zip(rows, (states[0], states[2])):
        for i, state in enumerate(stage):
            row[f"rho_{i}"] = n * state[0]
            row[f"pressure_{i}"] = audit.pressure(state, n)
            row[f"entropy_{i}"] = audit.entropy(state, n)
    lines = ["C2_FACE_AUDIT_V1 drift 4 0.25"]
    for tag, stage in zip(("OPEN", "PREDICT", "ACCEPT"), states):
        for i, state in enumerate(stage):
            lines.append(f"{tag} {i} " + " ".join(map(str, state)))
    for i in range(n):
        lines.append(f"RIGHT {i} 16 " + " ".join(str(x) for group in faces for x in group[i]))
    return rows, "\n".join([*lines, "END 4"])


def read(text):
    return audit.parse(text, "drift", 4, 0.25)


class TestReader(unittest.TestCase):
    def test_entropy_on_both_stages_and_shared_faces(self):
        rows, text = fixture()
        report = audit.audit(rows, *read(text))
        self.assertEqual((report["plane"], report["below"]), (1, 2))
        for stage, increase in (("euler", 1 / 64), ("heun", 1 / 256)):
            expected = (1 + increase) ** -audit.GAMMA - 1
            self.assertAlmostEqual(report[stage]["change"], expected, places=14)
        self.assertLess(report["max_passive"], 1e-13)
        self.assertLess(report["max_attribution"], 1e-13)
        self.assertGreater(report["heun"]["left"]["heun_correction"]["total"], 0)

    def test_secant_with_equal_and_unequal_mass_and_three_momenta(self):
        a = (2., 0.2, 0.1, -0.4, 3.)
        for m in (2., math.nextafter(2., 0.), 1.3, 2.7):
            b = (m, -0.3, 0.8, 0.1, 3.2)
            w, offset = audit.weights(a, b, 4, 0.2)
            projected = audit.project(w, audit.difference(b, a), 1.)["total"] + offset
            self.assertAlmostEqual(projected, audit.entropy(b, 4) / 0.2 - 1, places=14)

    def test_smooth_symmetry_and_pressure_at_seam(self):
        a, b = audit.smooth(0.375), audit.smooth(0.625)
        self.assertGreater(a[0], 0)
        for x, y, sign in zip(a, b, (-1, 1, 1, 1, -1)):
            self.assertAlmostEqual(x, sign * y, places=15)
        self.assertEqual(audit.smooth(1.), audit.smooth(0.))
        self.assertEqual(audit.smooth(0.5)[0], 0.)
        self.assertAlmostEqual(audit.smooth(1.)[1],
                               audit.K0 * (audit.MEAN / (1 + audit.D)) ** audit.GAMMA)

    def test_upwind_periodic_donor_and_flow_reversal(self):
        self.assertEqual(audit.upwind([1., 2., 3., 4.], [(1.,), (-2.,), (0.,), (-4.,)]),
                         [1., -6., 0., -4.])

    def test_reject_stage_or_exchange_corruption(self):
        rows, text = fixture()
        for index in range(7):
            states, faces = read(text)
            block = (states + faces)[index]
            block[0] = (*block[0][:4], block[0][4] + 1e-7)
            with self.assertRaisesRegex(ValueError, "balance"):
                audit.audit(rows, states, faces)

    def test_reject_malformed_or_wrong_sidecar(self):
        _, text = fixture()
        for bad in (text.replace("drift", "linear"), text.replace("0.25", "0.5", 1),
                    text.replace("RIGHT 0 16", "RIGHT 0 15"), text.replace("ACCEPT 2", "ACCEPT 1"),
                    text.replace(" 0.0 ", " nan ", 1), text + "\nextra", text[:-1]):
            with self.assertRaises(ValueError):
                read(bad)

    def test_reject_changed_profile(self):
        rows, text = fixture()
        rows[1]["entropy_2"] *= 1.001
        with self.assertRaisesRegex(ValueError, "profile"):
            audit.audit(rows, *read(text))


if __name__ == "__main__":
    unittest.main()
