"""Small deterministic tests. Submit one named method per REANA workflow."""
import unittest

import numpy as np
from numpy.testing import assert_allclose

from common import light, sightlines
from spiral import (KPC_PER_ARCSEC, RADII, area_weights, colours, inclined, isophotes,
                    metrics, sdss_grid)


class Checks(unittest.TestCase):
    def test_spectrum(self):
        # No dust and a grey screen. A flat rest Lnu is observed with the (1+z)
        # spectral-density factor. A second sloped spectrum distinguishes photon
        # weighting from energy weighting via an analytic polynomial integral.
        wave = np.arange(1000., 9100., .25)
        sed = np.stack([light.C / wave**2, wave])
        w = np.arange(3000., 7000.01, .5)
        t = 1 - abs(w - 5000) / 2000
        tau = np.array([0., .25, 2.])
        z = .1
        result = sdss_grid(wave, sed, (w, t), lambda x: np.ones_like(x), tau, z)
        # int lambda^2 T d_lambda, then int T/lambda d_lambda for the triangle.
        moment = 2000 * (5000**2 + 2000**2 / 6)
        norm = (7000*np.log(7000/5000) - 3000*np.log(5000/3000)) / 2000
        expected = np.outer([1+z, moment / (light.C * norm * (1+z)**2)], np.exp(-tau))
        assert_allclose(result, expected, rtol=2e-8, atol=0)
        print("max relative photon error", np.max(abs(result/expected - 1)))

    def test_rotation(self):
        # Dust at density 3 inside a unit half-width cubic Voronoi cell.
        d = np.vstack([np.eye(3), -np.eye(3)]) * 2
        sites = np.vstack([np.zeros(3), d])
        mesh = sites, np.r_[3., np.zeros(6)], [(0, d, -np.ones(3), np.ones(3))]
        x = np.array([[0., 0., 0.], [0., -.6, -.8], [0., 1.2, 1.6], [1.01, 0., 0.]])
        stars, camera = inclined(x, mesh, .8)
        sigma = sightlines.column(stars, 1, camera)
        assert_allclose(sigma, [3.75, 6.75, 0., 0.], rtol=1e-14, atol=1e-14)
        print("columns", sigma)

    def test_aperture(self):
        r = np.array([.3, .7, .85, 2.4, 3.])
        q = .7
        w = area_weights(r, q)
        assert_allclose(w.sum(), np.pi*q*(r[-1]**2-r[0]**2), rtol=1e-14)
        assert_allclose(w @ r, 2*np.pi*q*(r[-1]**3-r[0]**3)/3, rtol=1e-14)
        # Centre on the gap between four pixels. A quadratic elliptical profile
        # gives a bounded bilinear interpolation error, at most .25 per axis.
        y, x = np.indices((240, 240)) - 119.5
        image = ((x*x + (y/q)**2)[:, :, None]) * [1., 2., 4.]
        got = isophotes(image, r, q, .03)
        exact = (r/.03)**2
        self.assertLessEqual(np.max(abs(got[:, 0]-exact)), .25*(1+1/q**2))
        assert_allclose(colours(got), 2.5*np.log10(2), atol=1e-13)
        with self.assertRaises(ValueError):
            isophotes(image, np.array([8.]), q, .03)
        with self.assertRaises(ValueError):
            colours(np.array([1., 0., 2.]))
        print("area", w.sum())

    def test_colours(self):
        r = RADII * KPC_PER_ARCSEC
        mag = np.column_stack([22 + .1*r, 21 + .15*r, 20.5 + .16*r])
        f = 10**(-.4*mag)
        m = metrics(f, np.full_like(f, .01))
        assert_allclose(m["gradient_mag_kpc"], [-.05, -.01], atol=1e-13)
        assert_allclose(m["colours_mag"], metrics(f*1.3e25)["colours_mag"], atol=1e-13)
        self.assertTrue(np.all(np.array(m["colour_error_mag"]) > 0))
        print(m)


if __name__ == "__main__":
    unittest.main(verbosity=2)
