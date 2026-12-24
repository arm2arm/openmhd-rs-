#!/usr/bin/env python3
"""Reference values for the one-cell cooling and star formation checks.

Written from the two specifications, without calling the Rust code. The
coefficients, ion densities and exchange with the microwave background use
80-digit arithmetic. The histories use double precision, an implicit method of
order five and an explicit check of order eight.

Usage: oracle.py OUTPUT_DIRECTORY      (needs mpmath, NumPy and SciPy)
"""
import csv
import math
import pathlib
import sys

import mpmath as mp
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

mp.mp.dps = 80
K_B, H_P, C = mp.mpf("1.380649e-23"), mp.mpf("6.62607015e-34"), mp.mpf(299792458)
M_P, M_E = mp.mpf("1.67262192595e-27"), mp.mpf("9.1093837139e-31")
SIGMA, T_CMB = mp.mpf("6.6524587051e-29"), mp.mpf("2.72548")
X, Y = mp.mpf("0.76"), mp.mpf("0.24")
TEMPERATURES = ["1e3", "5e3", "1e4", "1e5", "5e5", "1e6", "1e8"]
DENSITIES = ["1e-8", "1e-6", "1e-3", "1", "1e2"]
# Made-up background of a plausible size; not a published table.
SYNTHETIC = [mp.mpf(v) for v in ("4e-14", "2e-14", "1e-17", "3e-25", "2e-25", "1e-27")]


def coefficients(t):
    """KWH96 Table 1 (cooling, erg cm^3/s) and Table 2 (reactions, cm^3/s)."""
    m = mp.mpf
    d5, d6 = 1 + mp.sqrt(t / 10**5), 1 + (t / 10**6) ** m("0.7")
    s, t3 = mp.sqrt(t), (t / 1000) ** m("-0.2")
    diel = t ** m("-1.5") * mp.exp(-470000 / t) * (1 + m("0.3") * mp.exp(-94000 / t))
    gaunt = m("1.1") + m("0.34") * mp.exp(-((m("5.5") - mp.log10(t)) ** 2) / 3)
    cooling = [
        m("7.50e-19") * mp.exp(-118348 / t) / d5,
        m("5.54e-17") * t ** m("-0.397") * mp.exp(-473638 / t) / d5,
        m("1.27e-21") * s * mp.exp(m("-157809.1") / t) / d5,
        m("9.38e-22") * s * mp.exp(m("-285335.4") / t) / d5,
        m("4.95e-22") * s * mp.exp(-631515 / t) / d5,
        m("8.70e-27") * s * t3 / d6,
        m("1.55e-26") * t ** m("0.3647"),
        m("3.48e-26") * s * t3 / d6,
        m("1.24e-13") * diel,
        m("1.42e-27") * gaunt * s,
    ]
    reactions = [
        m("8.4e-11") / s * t3 / d6,
        m("1.5e-10") * t ** m("-0.6353"),
        m("1.9e-3") * diel,
        m("3.36e-10") / s * t3 / d6,
        m("5.85e-11") * s * mp.exp(m("-157809.1") / t) / d5,
        m("2.38e-11") * s * mp.exp(m("-285335.4") / t) / d5,
        m("5.68e-12") * s * mp.exp(-631515 / t) / d5,
    ]
    return cooling, reactions


def species(rho, t, photo):
    """Ion densities by bisection of the charge balance: e, HI, HII, HeI, HeII, HeIII."""
    n_h, n_he = X * rho / M_P / 10**6, Y * rho / (4 * M_P) / 10**6
    _, (a1, a2, ad, a3, c1, c2, c3) = coefficients(t)

    def ions(e):
        up1, up2, up3 = c1 * e + photo[0], c2 * e + photo[1], c3 * e + photo[2]
        dn1, dn2, dn3 = a1 * e, (a2 + ad) * e, a3 * e
        total = dn2 * dn3 + up2 * dn3 + up2 * up3
        return (n_h * dn1 / (dn1 + up1), n_h * up1 / (dn1 + up1),
                n_he * dn2 * dn3 / total, n_he * up2 * dn3 / total, n_he * up2 * up3 / total)

    def charge(e):
        s = ions(e)
        return s[1] + s[3] + 2 * s[4]

    low, high = mp.mpf(10) ** -400, n_h + 2 * n_he
    while high / low - 1 > mp.mpf(10) ** -70:
        mid = mp.sqrt(low * high) if high / low > 2 else (low + high) / 2
        low, high = (mid, high) if charge(mid) > mid else (low, mid)
    return (low, *ions(low))


def evaluate(rho, t, photo, z=0):
    """Energy (J/kg), gross cooling and heating (J m^-3 s^-1) and the ion densities."""
    s = species(rho, t, photo)
    e, h1, h2, he1, he2, he3 = s
    cooling, _ = coefficients(t)
    target = [h1, he2, h1, he1, he2, h2, he2, he3, he2, h2 + he2 + 4 * he3]
    channels = [k * e * n / 10 for k, n in zip(cooling, target)]
    photoheating = (h1 * photo[3] + he1 * photo[4] + he2 * photo[5]) / 10
    microwave = microwave_loss(e * 10**6, z, t)
    energy = mp.mpf(3) / 2 * K_B * t * sum(s) * 10**6 / rho
    return energy, sum(channels) + max(microwave, 0), photoheating + max(-microwave, 0), s


def microwave_loss(electrons, z, t):
    radiation = T_CMB * (1 + mp.mpf(z))
    a_r = 8 * mp.pi**5 * K_B**4 / (15 * H_P**3 * C**3)
    return 4 * SIGMA * a_r * K_B / (M_E * C) * electrons * radiation**4 * (t - radiation)


def write(directory, name, header, rows):
    with open(directory / name, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def text(value):
    return mp.nstr(mp.mpf(value), 20, min_fixed=1, max_fixed=0)


# Two-phase model in double precision -----------------------------------------
GYR = 1e9 * 365.25 * 86400
BETA, A0, T0, YIELD = 0.1, 1000.0, 2.1 * GYR, 0.02
KM = float(K_B / M_P)
U_C = 1.5 * KM * 1e3 * (0.76 + 0.06)
U_4 = 1.5 * KM * 1e4 * (0.76 + 0.06)
U_SN = 1.5 * KM * 1e8 * (2 * 0.76 + 0.75 * 0.24)
RHO_TH = 1e-3 * 1e6 * float(M_P) / 0.76


def fast_evaluate(rho, t, photo):
    """The same network in double precision."""
    n_h, n_he = 0.76 * rho / float(M_P) * 1e-6, 0.06 * rho / float(M_P) * 1e-6
    d5, d6 = 1 + math.sqrt(t / 1e5), 1 + (t / 1e6) ** 0.7
    s, t3 = math.sqrt(t), (t / 1e3) ** -0.2
    diel = t**-1.5 * math.exp(-470000 / t) * (1 + 0.3 * math.exp(-94000 / t))
    a1, a2, a3 = 8.4e-11 / s * t3 / d6, 1.5e-10 * t**-0.6353 + 1.9e-3 * diel, 3.36e-10 / s * t3 / d6
    c1 = 5.85e-11 * s * math.exp(-157809.1 / t) / d5
    c2 = 2.38e-11 * s * math.exp(-285335.4 / t) / d5
    c3 = 5.68e-12 * s * math.exp(-631515.0 / t) / d5
    r1, r2, r3 = c1 / a1, c2 / a2, c3 / a3          # no ultraviolet background
    h1 = n_h / (1 + r1)
    he1 = n_he / (1 + r2 + r2 * r3)
    h2, he2, he3 = r1 * h1, r2 * he1, r2 * r3 * he1
    e = h2 + he2 + 2 * he3
    gaunt = 1.1 + 0.34 * math.exp(-((5.5 - math.log10(t)) ** 2) / 3)
    loss = e * (
        (7.5e-19 * math.exp(-118348 / t) + 1.27e-21 * s * math.exp(-157809.1 / t)) / d5 * h1
        + 9.38e-22 * s * math.exp(-285335.4 / t) / d5 * he1
        + (5.54e-17 * t**-0.397 * math.exp(-473638 / t) + 4.95e-22 * s * math.exp(-631515 / t)) / d5 * he2
        + (1.55e-26 * t**0.3647 + 1.24e-13 * diel) * he2
        + (8.7e-27 * h2 + 3.48e-26 * he3) * s * t3 / d6
        + 1.42e-27 * gaunt * s * (h2 + he2 + 4 * he3)
    )
    loss = 0.1 * loss + float(microwave_factor()) * e * 1e6 * (t - 2.72548)
    return 1.5 * KM * float(M_P) * t * (n_h + n_he + e) * 1e6 / rho, loss


_FACTOR = None


def microwave_factor():
    global _FACTOR
    if _FACTOR is None:
        _FACTOR = microwave_loss(mp.mpf(1), 0, mp.mpf(1000)) / (1000 - T_CMB)
    return _FACTOR


def fast_loss(rho, u):
    """Net loss (J m^-3 s^-1) and temperature of gas of a given energy."""
    t = brentq(lambda t: fast_evaluate(rho, t, None)[0] / u - 1, max(u / (2.6 * KM), 1e3),
               min(u / (1.2 * KM), 1e8), xtol=1e-9, rtol=1e-14)
    return fast_evaluate(rho, t, None)[1], t


def history(density, x0, t_hot, kind, final, count):
    """Integrates the clouds, hot gas, thermal energy and stars of 1 kg of gas."""
    rho0 = density * 1e6 * float(M_P) / 0.76
    volume = 1 / rho0
    hot0 = 1 - x0
    u_hot = fast_evaluate(hot0 * rho0, t_hot, None)[0]
    scale = final

    def rhs(tau, y):
        cold, hot, surplus = y[0], y[1], y[2]           # surplus = m_h (u_h - u_c)
        rho = (cold + hot) / volume
        t_star = T0 * math.sqrt(RHO_TH / rho)
        evaporation = A0 * (rho / RHO_TH) ** -0.8
        above = surplus / hot
        if kind == "heated":
            loss = -(hot / volume) * U_SN / T0 * volume
        else:
            loss = fast_loss(hot / volume, U_C + above)[0] * volume
        s = cold / t_star
        condensed = loss / above if kind == "condensing" else 0.0
        return [scale * v for v in (
            -s - evaporation * BETA * s + condensed,
            BETA * s + evaporation * BETA * s - condensed,
            BETA * U_SN * s - loss,
            (1 - BETA) * s,
        )]

    # d(m_h (u_h - u_c)) = d(U) - u_c d(m_g) = beta u_SN s - loss: Eq. (7) + (1).
    times = np.linspace(0, 1, count + 1)
    start = [x0, hot0, hot0 * (u_hot - U_C), 0.0]
    sizes = np.array([1, 1, U_SN, 1e-6])

    def stop(_, y):
        return (y[0] + y[1]) / volume / RHO_TH - 1

    stop.terminal, stop.direction = True, -1
    results = []
    for method, rtol in (("Radau", 1e-10), ("DOP853", 1e-12)):
        results.append(solve_ivp(rhs, (0, 1), start, method=method, t_eval=times, rtol=rtol,
                                 atol=rtol * 1e-4 * sizes, events=stop, max_step=1 / 64))
    a, b = results
    difference = max(np.max(np.abs(a.y[i] - b.y[i]) / np.max(np.abs(b.y[i]))) for i in range(4))
    if difference > 1e-8:
        raise SystemExit(f"{kind}: the two time integrations differ by {difference:.1e}")
    event = b.t_events[0][0] * scale if len(b.t_events[0]) else float("nan")
    rows = [(t * scale, c, h + c, m + U_C * (h + c), stars)
            for t, c, h, m, stars in zip(b.t, *b.y)]
    return rows, event, difference


def main():
    directory = pathlib.Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for t in TEMPERATURES:
        cooling, reactions = coefficients(mp.mpf(t))
        rows.append([t, *map(text, cooling + reactions)])
    write(directory, "coefficients.csv", ["temperature"] + [f"c{i}" for i in range(10)]
          + [f"r{i}" for i in range(7)], rows)

    rows = []
    for name, photo in (("none", [mp.mpf(0)] * 6), ("synthetic", SYNTHETIC)):
        for n in DENSITIES:
            rho = mp.mpf(n) * 10**6 * M_P / X
            for t in TEMPERATURES:
                energy, cooled, heated, s = evaluate(rho, mp.mpf(t), photo)
                rows.append([name, n, t, *map(text, (energy, cooled, heated, *s))])
    write(directory, "ionization.csv", ["background", "hydrogen_per_cm3", "temperature", "energy",
          "cooling", "heating", "electrons", "hi", "hii", "hei", "heii", "heiii"], rows)

    rows = []
    for z in (0, 3):
        radiation = T_CMB * (1 + z)
        for t in (radiation / 2, radiation, 2 * radiation, mp.mpf(1000), mp.mpf(10) ** 8):
            rows.append([z, text(t), text(microwave_loss(mp.mpf(10) ** 6, z, t))])
    write(directory, "microwave.csv", ["redshift", "temperature", "loss_per_1e6_electrons"], rows)

    final = T0 / 2**18
    rows, notes = [], []
    for case, density, x0, t_hot, kind in (
        ("O02", 1.0, 0.5, 3e5, "condensing"),
        ("O03", 0.1, 0.2, 2e4, "clouds"),
        ("O04", 0.1, 0.2, 2e4, "heated"),
        ("O06", (1 + 1e-6) * 1e-3, 0.9, 3e5, "condensing"),
    ):
        values, event, difference = history(density, x0, t_hot, kind, final, 32)
        rows += [[case, *(repr(float(v)) for v in row)] for row in values]
        notes.append([case, repr(float(event)), f"{difference:.1e}"])
        print(case, "event", event, "difference", difference, file=sys.stderr)
    write(directory, "histories.csv", ["case", "time", "cold", "gas", "thermal", "stars"], rows)
    write(directory, "events.csv", ["case", "threshold_time", "method_difference"], notes)


if __name__ == "__main__":
    main()
