"""BC03 mixtures, H recombination spectra and rest-frame photon photometry."""
from hashlib import sha256
from pathlib import Path
import tarfile
import zipfile

import numpy as np
from scipy.sparse import csr_matrix

import light
from .catalogue import Catalogue, Config, METALS
from .nebular import BALMER, LINE_ERG, LSUN, LYMAN, cloud, continuum_erg, ionizing


def _lines(wave, filters):
    # The line integral has no pixel width factor. Use the same denominator as
    # light.bands and evaluate the measured throughput at the line itself.
    result = []
    for band in light.BANDS:
        with filters.open(f"wfc3_uvis2_{band}.txt") as f:
            w, t = np.loadtxt(f).T
        grid = np.union1d(w, wave[(wave > w[0]) & (wave < w[-1])])
        denom = light.integrate(np.interp(grid, w, t)/grid, grid)
        result.append(BALMER*np.interp(BALMER, w, t)/(light.C*denom))
    return np.stack(result, axis=1)


class Library:
    """Load once and reuse across frames. No extraction or network access."""
    def __init__(self, directory):
        root = Path(directory)
        for file, digest in (("bc03.tar.gz", light.BC03), ("UVIS.zip", light.UVIS)):
            if sha256((root/file).read_bytes()).hexdigest() != digest:
                raise ValueError(f"{file} differs from the original archive")
        templates = []
        with tarfile.open(root/"bc03.tar.gz") as archive, zipfile.ZipFile(root/"UVIS.zip") as f:
            for i, z in enumerate(METALS):
                ages, wave, sed = light.spectra(archive, 22+10*i, z)
                if i == 0:
                    a, w = ages, wave
                elif not (np.array_equal(ages, a) and np.array_equal(wave, w)):
                    raise ValueError("inconsistent BC03 axes")
                templates.append(sed)
            self._setup(a, w, np.stack(templates), light.bands(w, f), _lines(w, f))

    def _setup(self, ages, wave, templates, response, line_response):
        self.ages, self.wave = ages, wave  # yr, A
        self.response, self.line_response = response, line_response
        if not (np.isfinite(templates).all() and np.all(templates >= 0)
                and np.all(np.diff(ages) > 0) and np.all(np.diff(wave) > 0)
                and templates.shape == (len(METALS), len(ages), len(wave))
                and not np.any(response[wave <= LYMAN])):
            raise ValueError("invalid templates or ionizing band")
        self.sed = templates.reshape(-1, len(wave))
        self.q, self.lyc = ionizing(wave, self.sed)
        self.nebula = continuum_erg(wave)/LSUN

    def sources(self, initial, frame, config=Config()):
        return Sources(self, initial, frame, config)


def _bracket(axis, values):
    if np.any((values < axis[0]) | (values > axis[-1])):
        raise ValueError("outside SSP grid")
    lo = np.clip(np.searchsorted(axis, values)-1, 0, len(axis)-2)
    f = np.log(values/axis[lo]) / np.log(axis[lo+1]/axis[lo])
    return lo, f


def _stage(stage):
    if stage not in ("stellar", "intrinsic", "cloud"):
        raise ValueError("expected stellar, intrinsic or cloud")


class Sources(Catalogue):
    """Frame-order, per-particle emission. No diffuse ISM except in direct()."""
    def __init__(self, lib, initial, frame, config):
        super().__init__(initial, frame, config)
        self.lib = lib
        iz, fz = _bracket(METALS, self.z)
        self.floor = self.age_gyr*1e9 < lib.ages[0]
        ia, fa = _bracket(lib.ages, np.maximum(self.age_gyr*1e9, lib.ages[0]))
        # One positive, mass-normalized mixture for every wavelength, including LyC.
        n = len(lib.ages)
        w = np.column_stack(((1-fz)*(1-fa), (1-fz)*fa, fz*(1-fa), fz*fa))
        index = (iz*n+ia)[:, None] + np.array([0, 1, n, n+1])
        self.mix = csr_matrix(((w*self.mass[:, None]).ravel(), index.ravel(),
                               4*np.arange(len(iz)+1)), shape=(len(iz), len(lib.sed)))
        self.young = (self.age_gyr*1000 < config.nebular_myr) & (config.nebular_myr > 0)
        self.embedded = (self.age_gyr*1000 < config.cloud_myr) & (config.cloud_myr > 0)
        self.gas = self.young * config.gas_fraction
        self.q = self.mix @ lib.q
        self.q_gas = self.q*self.gas
        self.lyc = self.mix @ lib.lyc
        self.screen = cloud(lib.wave, config)
        self.line_screen = cloud(BALMER, config)

    def lines(self, stage="cloud"):
        """Air wavelengths in A and integrated line luminosities [N,4] in Lsun."""
        _stage(stage)
        out = self.q_gas[:, None] * (LINE_ERG/LSUN)
        if stage == "stellar":
            out.fill(0.)
        if stage == "cloud":
            out[self.embedded] *= self.line_screen
        return BALMER.copy(), out

    def continuum(self, wave_A, stage="cloud", rows=slice(None)):
        """Lsun/A [selected rows, W], without lines. Use slices for large grids."""
        _stage(stage)
        wave = np.asarray(wave_A, dtype=float)
        grid = self.lib.wave
        if wave.ndim != 1 or not np.all((wave >= grid[0]) & (wave <= grid[-1])):
            raise ValueError("expected a wavelength vector within the BC03 grid")
        hi = np.clip(np.searchsorted(grid, wave), 1, len(grid)-1)
        f = (wave-grid[hi-1]) / (grid[hi]-grid[hi-1])
        tables = self.lib.sed
        sed = self.mix[rows] @ ((1-f)*tables[:, hi-1] + f*tables[:, hi])
        if stage != "stellar":
            sed[:, wave <= LYMAN] *= 1-self.gas[rows, None]
            sed += self.q_gas[rows, None] * (continuum_erg(wave)/LSUN)
        if stage == "cloud":
            sed[self.embedded[rows]] *= cloud(wave, self.config)
        return sed

    def binned(self, edges_A, stage="cloud"):
        """Lsun/Hz [N, bins, 3]. Sum over bins for full-band luminosities.

        Group the native response quadrature nodes and exact line wavelengths.
        Bins are left-closed, with the last edge inclusive. Cover all support.
        """
        _stage(stage)
        edges = np.asarray(edges_A, dtype=float)
        lib = self.lib
        ok = np.any(lib.response > 0, axis=1)
        w = lib.wave[ok]
        if (edges.ndim != 1 or len(edges) < 2 or not np.all(np.diff(edges) > 0)
                or edges[0] > min(w[0], BALMER.min()) or edges[-1] < max(w[-1], BALMER.max())):
            raise ValueError("bins must span all response nodes and lines")
        out = np.zeros((len(self.ids), len(edges)-1, 3))
        in_cloud = self.embedded if stage == "cloud" else np.zeros(len(out), bool)
        line_flux = self.lines(stage)[1]
        cut = np.searchsorted(lib.wave, edges)
        cut[-1] = np.searchsorted(lib.wave, edges[-1], side="right")
        for b, (start, stop) in enumerate(zip(cut, cut[1:])):
            s = slice(start, stop)
            response = lib.response[s]
            if not np.any(response):
                continue
            table = lib.sed[:, s]
            out[:, b] = self.mix @ (table @ response)
            if stage != "stellar":
                out[:, b] += self.q_gas[:, None] * (lib.nebula[s] @ response)
            if np.any(in_cloud):
                attenuated = response * self.screen[s, None]
                out[in_cloud, b] = self.mix[in_cloud] @ (table @ attenuated)
                out[in_cloud, b] += self.q_gas[in_cloud, None] * (lib.nebula[s] @ attenuated)
        for j, b in enumerate(np.searchsorted(edges[1:-1], BALMER, side="right")):
            out[:, b] += line_flux[:, j, None] * lib.line_response[j]
        return out

    def bands(self, stage="cloud"):
        """Lsun/Hz [N,3] in light.BANDS order, no diffuse ISM."""
        return self.binned([0., np.inf], stage)[:, 0]

    def direct(self, sigma, opacity, stage="cloud", batch=256):
        """Apply the legacy per-star foreground column (Msun/kpc^2) at every node."""
        from dust import SURFACE_CGS
        _stage(stage)
        sigma = np.asarray(sigma, dtype=float)
        if sigma.shape != self.mass.shape or not np.all(np.isfinite(sigma) & (sigma >= 0)):
            raise ValueError("invalid dust columns")
        lib = self.lib
        idx = np.flatnonzero(np.any(lib.response > 0, axis=1))
        s = slice(idx[0], idx[-1]+1)
        wavelength = lib.wave[s]
        k = opacity(wavelength * 1e-4) * SURFACE_CGS
        kl = opacity(BALMER * 1e-4) * SURFACE_CGS
        line = self.lines(stage)[1]
        out = self.bands(stage)
        dusty = np.flatnonzero(sigma)
        table = np.ascontiguousarray(lib.sed[:, s])
        for i in range(0, len(dusty), batch):
            j = dusty[i:i+batch]
            sed = self.mix[j] @ table
            if stage != "stellar":
                sed += self.q_gas[j, None] * lib.nebula[s]
            if stage == "cloud":
                sed[self.embedded[j]] *= self.screen[s]
            sed *= np.exp(-sigma[j, None]*k)
            out[j] = sed @ lib.response[s]
            out[j] += (line[j] * np.exp(-sigma[j, None]*kl)) @ lib.line_response
        return out

    def budget(self):
        """All particles, all wavelengths. Luminosities in Lsun, Q in s^-1."""
        lib = self.lib
        red = lib.wave > LYMAN
        w = np.r_[LYMAN, lib.wave[red]]
        j = np.searchsorted(lib.wave, LYMAN)
        f = (LYMAN-lib.wave[j-1]) / (lib.wave[j]-lib.wave[j-1])
        edge = (1-f)*lib.sed[:, j-1] + f*lib.sed[:, j]
        stellar = np.column_stack((edge, lib.sed[:, red]))
        neb = np.r_[0., lib.nebula[red]]
        transmission = np.r_[cloud(np.nextafter(LYMAN, np.inf), self.config), self.screen[red]]
        lstar = self.mix @ light.integrate(stellar, w)
        lcont = self.q_gas * light.integrate(neb, w)
        lines = self.lines("intrinsic")[1]
        rest = self.lyc*self.gas - lcont - lines.sum(axis=1)
        if np.any(rest < 0):
            raise ValueError("nebula radiates more than its ionizing input")
        lost = self.mix @ light.integrate(stellar*(1-transmission), w)
        lost += self.q_gas * light.integrate(neb*(1-transmission), w)
        lost += lines @ (1-self.line_screen)
        lost[~self.embedded] = 0.
        st = (lstar+self.lyc).sum()
        escaped = (self.lyc*(1-self.gas)).sum()
        intrinsic = lstar.sum() + escaped + lines.sum() + lcont.sum()
        return dict(q_all=self.q.sum(), q_young=self.q[self.young].sum(),
                    q_gas=self.q_gas.sum(), q_unprocessed=(self.q-self.q_gas).sum(),
                    stellar=st, lyc=self.lyc.sum(), lyc_gas=(self.lyc*self.gas).sum(),
                    lyc_unprocessed=escaped, nebular_continuum=lcont.sum(),
                    balmer=lines.sum(axis=0).tolist(), unmodelled=rest.sum(),
                    intrinsic=intrinsic, cloud_removed=lost.sum(), cloud=intrinsic-lost.sum(),
                    closure_relative=(st-intrinsic-rest.sum())/st)
