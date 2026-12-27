"""One REANA control for the additional optical depths, using three narrow bands."""
from pathlib import Path
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dust
sys.path.pop(0)


class Transmission(unittest.TestCase):
    def test_strong_extinction(self):
        # A diagonal response admits only one wavelength in each band.
        # Its exact log transmission is -tau times the relative opacity.
        wave = np.array([3500., 4400., 5500.])
        ages = np.array([1.e6, 12.e9])
        ssp = np.array([[7., 2., 1.], [1., 3., 9.]])

        def opacity(wavelength):
            return .55 / wavelength

        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with tarfile.open(folder / "bc03.tar.gz", "w:gz"), zipfile.ZipFile(folder / "UVIS.zip", "w"):
                pass
            with patch.object(dust.light, "spectra", return_value=(ages, wave, ssp)), \
                    patch.object(dust.light, "bands", return_value=np.eye(3)):
                old, _ = dust.transmission(folder, opacity)
                fine, err = dust.transmission(folder, opacity, extended=True)

        def evaluate(fn, value):
            stars = SimpleNamespace(z=np.full(value.size, .01), tag=np.ones(value.size),
                                    born=np.full(value.size, -1.))
            return fn(stars, .5, value)

        base = np.linspace(0., 50., 1001)
        np.testing.assert_array_equal(evaluate(old, base), evaluate(fine, base))
        with self.assertRaises(ValueError):
            evaluate(old, np.array([50.01]))
        tau = np.linspace(50., 250., 4011)
        actual = np.log(evaluate(fine, tau))
        exact = -tau[:, None] * opacity(wave * 1.e-4)
        residual = np.max(abs(actual - exact))
        self.assertTrue(np.all(np.diff(actual, axis=0) < 0))
        self.assertLess(err, .003)
        self.assertLess(residual, .0001)
        with self.assertRaises(ValueError):
            evaluate(fine, np.array([250.01]))
        print(f"Maximum absolute error in log transmission at large depth {residual:.8g}")


if __name__ == "__main__":
    unittest.main()
