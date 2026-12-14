"""Independent analytic controls and damage checks for switched-clock traces."""
from math import pi, sqrt, tau
import unittest

import numpy as np

from boxes import BOOST, GUIDE, boxes, divergence, harmonic
from replay import END, GRID, clocks, measure


def records(n=8):
    count = n**3
    lines = ["WAVE 8 4 rest", f"STATE 0 {count}"]
    for i in range(1, 17):
        active, faces, mixed, pending = [(512, 1536, 128, 0), (0, 0, 0, 0),
                                         (256, 832, 128, 128), (0, 0, 0, 128)][i % 4]
        lines.append(f"TICK {i} {i*END/16} 256 256 {active} {faces} {mixed} {pending} 1 .1 0 0 0 0 0 0 0")
        if i % 4 == 0:
            lines.append(f"STATE {i*END/16} {count}")
    return "\n".join(lines)+"\n"


def exact_record(n, t):
    x, center, width = boxes(n, t)
    data = np.zeros((n, n, n, 26))
    data[..., 0] = np.arange(n**3).reshape((n,)*3)
    data[..., 1:4] = x+t*BOOST
    data[..., 4:7] = center+t*BOOST
    data[..., 7] = data[..., 8] = np.prod(width, axis=-1)
    data[..., 13] = .1
    field = harmonic(center, width, t)
    data[..., 9:12] = (field-GUIDE+BOOST)*data[..., 8:9]
    data[..., 14:17] = data[..., 17:20] = field
    data[..., 20:23] = data[..., 23:26] = divergence(field, width)
    return data


class WaveChecks(unittest.TestCase):
    def test_seam_motion_and_harmonic_against_tensor_quadrature(self):
        # Integrate the rotating vector on one seam box by Gauss quadrature.
        nodes, weights = np.polynomial.legendre.leggauss(10)
        for n in GRID:
            x, c, w = boxes(n, END)
            np.testing.assert_allclose(c[0, 0, 0]-.5*w[0, 0, 0], 0, atol=1e-15)
            np.testing.assert_allclose(c[-1, -1, -1]+.5*w[-1, -1, -1], 1, atol=1e-15)
            self.assertGreater(float(np.max(np.abs(c-x))), 1e-9)
            self.assertAlmostEqual(float(np.prod(w, axis=-1).sum()), 1., delta=1e-14)
            idx = (0, n//3, n-1)
            offset = np.stack(np.meshgrid(nodes, nodes, nodes, indexing="ij"), axis=-1)
            q = c[idx]+.5*w[idx]*offset
            phase = np.exp(1j*tau*(q[..., 0]+2*q[..., 1]+3*q[..., 2]+sqrt(14)*END))
            z = np.einsum("i,j,k,ijk->", weights, weights, weights, phase)/8
            perp = np.array([2., -1., 0.])/sqrt(5)
            expected = GUIDE+.1*(perp*z.imag+np.cross(GUIDE, perp)*z.real)
            np.testing.assert_allclose(harmonic(c[idx], w[idx], END), expected, atol=2e-15, rtol=0)

    def test_initial_fourier_symbol(self):
        for n in GRID:
            _, c, w = boxes(n, 0.)
            data = divergence(harmonic(c, w, 0.), w)
            k = np.arange(1., 4.)
            symbol = n*np.sin(2*pi*k/n)
            expected = .1*np.prod(np.sinc(k/n))*np.linalg.norm(np.cross(GUIDE, symbol))/sqrt(2)
            rms = np.sqrt(np.mean(data**2, axis=(0, 1, 2)))
            np.testing.assert_allclose(rms[:2], expected, atol=2e-13, rtol=0)

    def test_rectangular_linear_and_limited_flux(self):
        _, c, w = boxes(8, END)
        # Intercept and transverse slopes are nonzero. The limited fit
        # reconstructs all interior face values exactly for affine fields.
        field = c @ np.array([[1., -.2, .5], [.1, 2., .1], [.2, -.3, -1.]])+.3
        d = divergence(field, w)
        inner = d[2:-2, 2:-2, 2:-2]
        np.testing.assert_allclose(inner[..., 0], 2., atol=2e-13, rtol=0)
        np.testing.assert_allclose(inner[..., 2], 2., atol=2e-13, rtol=0)
        self.assertGreater(float(np.max(abs(inner[..., 1]-2))), 1e-6)
        np.testing.assert_allclose((d*np.prod(w, axis=-1)[..., None]).sum((0, 1, 2))[1:],
                                   0, atol=1e-13)
        jump = np.zeros_like(field)
        jump[..., 0] = c[..., 0] < .5
        d = divergence(jump, w)
        np.testing.assert_allclose(d[..., 1], d[..., 2], rtol=0, atol=1e-14)
        self.assertGreater(np.max(np.abs(d[..., 2])), 1)

    def test_cell_damage_and_boost(self):
        r = exact_record(8, END)
        found = measure(r, 8, END, "boost")
        self.assertEqual(found["field"], 0)
        self.assertLess(found["momentum"], 1e-15)
        for col in (0, 1, 6, 7, 14, 17, 20, 21, 22, 23, 24, 25):
            bad = r.copy()
            bad[0, 0, 0, col] += 1e-4
            with self.subTest(col=col), self.assertRaises(ValueError):
                measure(bad, 8, END, "boost")
        with self.assertRaisesRegex(ValueError, "position"):
            measure(r, 8, END, "rest")

    def test_tick_damage(self):
        text = records()
        self.assertEqual(clocks(text, 8, 4, "rest")["ticks"], 16)
        for broken in (text.replace("256 256", "255 257", 1),
                       text.replace("832", "831", 1), text.replace("128 128", "128 0", 1),
                       text.replace(" .1 0 0", " .1 1 0", 1), text.replace(" .1 ", " nan ", 1),
                       text.replace("TICK 7", "TICK 6"), text.replace("STATE 0 ", "STATE 1 "),
                       text+"more\n", text[:100]):
            with self.assertRaises(ValueError):
                clocks(broken, 8, 4, "rest")


if __name__ == "__main__":
    unittest.main()
