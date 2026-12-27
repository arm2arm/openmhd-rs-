"""An H-only case-B budget per ionization, before an optional birth cloud."""
import numpy as np

from light import C, integrate

H = 6.62607015e-27  # erg s
LSUN = 3.828e33  # erg/s, nominal solar luminosity for unit conversion
LYMAN = 911.8  # Angstrom
LY_ALPHA = 1215.67
BALMER = np.array([6562.80, 4861.32, 4340.46, 4101.73])  # H alpha through delta
LINE_ERG = 4.78e-13 * np.array([2.86, 1., .468, .259])
ALPHA_B = 2.59e-13  # cm^3/s at 10^4 K
T = 1.e4
KT = 1.380649e-16 * T


def ionizing(wave, flux):
    """Trapezoids through the Lyman edge. Input Lsun/A, output s^-1 and Lsun."""
    i = np.searchsorted(wave, LYMAN)
    if i == 0 or i == len(wave):
        raise ValueError("spectrum must bracket the H edge")
    w = np.append(wave[:i], LYMAN)
    f = (LYMAN-wave[i-1]) / (wave[i]-wave[i-1])
    limit = (1-f)*flux[..., i-1] + f*flux[..., i]
    sed = np.concatenate((flux[..., :i], limit[..., None]), axis=-1)
    return integrate(sed*w, w) * (LSUN/(H*C)), integrate(sed, w)


def continuum_erg(wave):
    """Rest-frame erg/A per H recombination. See README for the approximation."""
    w = np.asarray(wave, dtype=float)
    y = LY_ALPHA / w
    x = H*C / (w*KT)
    # Fernandez & Komatsu (2006), eqs 10–16. Only h nu >= Ry/n^2 contributes.
    n = np.arange(2., 101.)
    xn = (H*C/(LYMAN*KT))/n**2
    tail = np.cumsum((1.05 * xn * np.exp(xn) / n)[::-1])
    n_terms = np.searchsorted(xn[::-1], x, side="right")
    gamma = 5.44e-39 * (1.1 + np.r_[0., tail][n_terms])
    ff_fb = (4*np.pi/(ALPHA_B*np.sqrt(T))) * gamma * np.exp(-x)
    # Two-photon PDF in y = nu/nu_Lya. Renormalize the rounded fit.
    d = (y-.5)**2
    norm = 1.307 - 2.627/12 + 2.563/80 - 51.69/448
    pdf = (1.307 + d*(-2.627 + d*(2.563 - 51.69*d))) / norm
    two = np.where(y < 1., .36 * 2 * H * y * np.maximum(pdf, 0.), 0.)
    return np.where(w > LYMAN, (two + ff_fb)*C/w**2, 0.)


def cloud(wave, config):
    """Additional *nonionizing* effective attenuation in a young source."""
    wave = np.asarray(wave)
    tau = config.cloud_tau_v * (wave/5500.)**config.cloud_slope
    return np.where(wave > LYMAN, np.exp(-tau), 1.)
