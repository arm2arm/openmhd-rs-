"""Small independent controls, each run separately on REANA. No archived spectra."""
from dataclasses import replace
from unittest import TestCase

import numpy as np

from dust import SURFACE_CGS
from light import C
from . import Catalogue, Config, Library
from .catalogue import METALS, uniform
from .nebular import BALMER, H, LINE_ERG, LSUN, LYMAN, continuum_erg, ionizing


def frames():
    initial = dict(t=0., ids=np.array([0, 7, 2**64-1], dtype=np.uint64),
                   x=np.array([[1., 0., 0.], [8., 0., .3], [0., 0., 2.]]),
                   mass=np.array([1., 2., 1.]), z=np.full(3, .01),
                   born=np.full(3, -1.), tag=np.array([1, 1, 2]))
    frame = dict(t=.5, ids=np.array([7, 6, 2**64-1, 0, 8, 9], dtype=np.uint64),
                 x=np.zeros((6, 3)), mass=np.array([2., 1., 1., 1., 2., 4.]),
                 z=np.array([.01, .05, .01, .01, .0001, .05]),
                 born=np.array([-1., .5, -1., -1., .48, .5]), tag=np.array([1, 3, 2, 1, 3, 3]))
    return initial, frame


def fixture():
    lib = Library.__new__(Library)
    ages = np.array([1.e5, 1.e7, 2.e10])
    wave = np.r_[100., 500., 905., 915., np.arange(1000., 12000., 10.), 16000.]
    z = np.arange(1., len(METALS)+1)[:, None, None]
    sed = z * np.array([3., 2., 1.])[None, :, None] * np.ones_like(wave)
    response = np.zeros((len(wave), 3))
    response[np.searchsorted(wave, [5500., 4300., 3300.]), np.arange(3)] = 1.e-11
    lines = np.arange(1., 13.).reshape(4, 3) * 1.e-15
    lib._setup(ages, wave, sed, response, lines)
    return lib


class Checks(TestCase):
    def test_identity(self):
        a, b = frames()
        s = Catalogue(a, b, Config())
        start = Catalogue(a, a, Config())
        np.testing.assert_array_equal(s.r0[[3, 0, 2]], [1., 8., 2.])
        np.testing.assert_array_equal(s.age_gyr[[3, 0, 2]], start.age_gyr+.5)
        np.testing.assert_array_equal(s.z[[3, 0, 2]], start.z)
        np.testing.assert_array_equal(s.age_gyr[[1, 4, 5]], (.5-b["born"])[[1, 4, 5]])
        np.testing.assert_array_equal(s.z[[1, 4, 5]], [.05, .0001, .05])
        self.assertEqual(uniform(np.array([0]), 0, 1)[0], (0xe220a8397b1dc+.5)*2.**-52)
        self.assertFalse(np.array_equal(Catalogue(a, a, Config(seed=99)).z, start.z))
        zero = Config(disc_age_sigma=0., disc_scatter=0., bulge_scatter=0.)
        flat = Catalogue(a, b, zero)
        np.testing.assert_allclose(flat.age_gyr[[3, 0]], [8., 5.])
        np.testing.assert_allclose(np.log10(flat.z[[3, 0, 2]]/.02), [.088, -.08, -.16])
        np.testing.assert_array_equal(Catalogue(a, b, Config(profiles=False)).age_gyr[[3, 0, 2]],
                                      [5.5, 5.5, 10.5])

    def test_rejection(self):
        a, b = frames()
        for key, index, value in [("ids", 0, 0), ("ids", 0, 11), ("tag", 0, 2),
                                  ("mass", 0, 0), ("born", 1, .6), ("z", 1, .051),
                                  ("z", 1, .0000999), ("z", 0, np.nan)]:
            v = b[key].copy()
            v[index] = value
            with self.assertRaises(ValueError):
                Catalogue(a, {**b, key: v}, Config())
        for kw in [dict(cloud_tau_v=-1), dict(gas_fraction=1.1), dict(disc_dex=np.nan)]:
            with self.assertRaises(ValueError):
                Config(**kw)
        s = fixture().sources(a, b)
        with self.assertRaises(ValueError):
            s.binned([3000., 5000.])
        with self.assertRaises(ValueError):
            s.continuum([99.])
        with self.assertRaises(ValueError):
            s.bands("dust")

    def test_ionizing(self):
        w = np.array([100., 900., 915., 3000.])
        q, l = ionizing(w, np.array([2., 2., 2., 1.e20]))
        self.assertAlmostEqual(l/(2*(LYMAN-100)), 1., places=13)
        self.assertAlmostEqual(q/((LYMAN**2-100**2)*LSUN/(H*C)), 1., places=13)
        np.testing.assert_array_equal(ionizing(w, np.array([0., 0., 0., 5.])), [0., 0.])
        # A Balmer jump and no ionizing re-emission from the case-B continuum.
        short, blue, red = continuum_erg(np.array([900., 3645., 3650.]))
        self.assertEqual(short, 0.)
        self.assertGreater(blue, red)
        x = np.geomspace(LYMAN, 1.6e6, 20000)
        e = continuum_erg(x)
        self.assertTrue(np.all(np.isfinite(e) & (e >= 0)))
        self.assertLess(np.sum(np.diff(x)*(e[1:]+e[:-1])/2)+LINE_ERG.sum(), H*C/LYMAN)

    def test_budget(self):
        c = Config(gas_fraction=.65)
        s = fixture().sources(*frames(), c)
        b = s.budget()
        self.assertAlmostEqual(b["q_gas"]/b["q_young"], .65, places=14)
        self.assertAlmostEqual((b["q_gas"]+b["q_unprocessed"])/b["q_all"], 1., places=14)
        self.assertAlmostEqual(sum([b["unmodelled"], b["nebular_continuum"],
                                    *b["balmer"]])/b["lyc_gas"], 1., places=14)
        self.assertLess(abs(b["closure_relative"]), 1.e-13)
        self.assertGreater(b["cloud_removed"], 0.)
        self.assertAlmostEqual((b["cloud"]+b["cloud_removed"])/b["intrinsic"], 1., places=14)
        young = [1, 5]
        line = s.lines("intrinsic")[1]
        np.testing.assert_allclose(line[young, 1]*LSUN/s.q_gas[young], 4.78e-13, atol=0)
        np.testing.assert_allclose(line[1]/line[1, 1], [2.86, 1., .468, .259])
        np.testing.assert_array_equal(line[~s.young], 0.)
        np.testing.assert_allclose(s.continuum([800.], "intrinsic")[young],
                                   .35*s.continuum([800.], "stellar")[young])
        disabled = fixture().sources(*frames(), replace(c, gas_fraction=0., cloud_tau_v=0.))
        np.testing.assert_allclose(disabled.bands("stellar"), disabled.bands("cloud"), rtol=2e-14)
        self.assertEqual(disabled.budget()["cloud_removed"], 0.)

    def test_spectral(self):
        lib = fixture()
        s = lib.sources(*frames())
        self.assertEqual(s.floor.sum(), 2)
        np.testing.assert_allclose(np.asarray(s.mix.sum(axis=1)).ravel(), s.mass)
        np.testing.assert_array_equal(s.continuum([5500.], "stellar")[[1, 5], 0], [18., 72.])
        np.testing.assert_allclose(s.bands()[5], 4*s.bands()[1])
        np.testing.assert_allclose(s.continuum([5500.], rows=slice(1, 2)),
                                   s.continuum([5500.])[1:2])
        for stage in ("stellar", "intrinsic", "cloud"):
            wave, lines = s.lines(stage)
            np.testing.assert_array_equal(wave, BALMER)
            integrated = s.continuum(lib.wave, stage) @ lib.response + lines @ lib.line_response
            np.testing.assert_allclose(s.bands(stage), integrated, rtol=1e-13)
            bins = s.binned([0., 3300., 4101.73, 4500., 5100., 6562.80, 12000.], stage)
            np.testing.assert_allclose(bins.sum(axis=1), integrated, rtol=1e-13)
        np.testing.assert_allclose(s.continuum([5500.])[1, 0] /
                                   s.continuum([5500.], "intrinsic")[1, 0], np.exp(-.7))
        np.testing.assert_allclose(s.bands()[~s.young], s.bands("stellar")[~s.young])
        self.assertTrue(np.all(s.bands("intrinsic")[s.young] > s.bands("stellar")[s.young]))

    def test_diffuse(self):
        s = fixture().sources(*frames())
        sigma = np.array([0., 1., 2., 0., 3., 4.])
        grey = lambda w: np.ones_like(w)/SURFACE_CGS
        for stage in ("stellar", "intrinsic", "cloud"):
            flux = s.bands(stage)
            np.testing.assert_array_equal(s.direct(sigma*0, grey, stage), flux)
            np.testing.assert_allclose(s.direct(sigma, grey, stage, batch=2),
                                       flux*np.exp(-sigma[:, None]), rtol=2e-13)
        with self.assertRaises(ValueError):
            s.direct(-sigma, grey)
