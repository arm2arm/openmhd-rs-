"""Print the result tables of the gas blob from the committed outputs.

usage: tables.py gas | magnetic
"""

import sys

UP = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def read(name):
    with open(f"evidence/{name}.txt", encoding="utf-8") as file:
        return {key: value for key, value in (line.split() for line in file if len(line.split()) == 2)}


def power(value):
    """1.23 × 10⁻⁴"""
    if value == 0:
        return "0"
    digits, exponent = f"{value:.2e}".split("e")
    return f"{digits} × 10{str(int(exponent)).translate(UP)}"


def short(value):
    """1.23e−4"""
    digits, exponent = f"{value:.2e}".split("e")
    return "0" if value == 0 else f"{digits}e{int(exponent)}".replace("-", "−")


def show(names, runs):
    for title, key, form in names:
        print(f"| {title} | " + " | ".join(form(float(run[key])) for run in runs) + " |")


if sys.argv[1] == "gas":
    show(
        [
            ("Final core mass", "core_mass", "{:.12g}".format),
            ("Final core inward speed", "core_inward_speed", "{:.12g}".format),
            ("Minimum density", "min_density", "{:.12g}".format),
            ("Minimum pressure", "min_pressure", "{:.12g}".format),
            ("Maximum relative mass error", "relative_mass_error", power),
            ("Maximum relative momentum error", "relative_momentum_error", power),
            ("Maximum relative gas-energy work error", "relative_energy_work_error", power),
            ("Maximum relative L1 kick work error", "relative_kick_work_error", power),
        ],
        [read(f"20261211/{case}/stdout") for case in ("gravity", "control")],
    )
else:
    show(
        [
            ("Core mass at 1/8", "core_mass", "{:.8f}".format),
            ("Inward speed at 1/8", "core_inward_speed", lambda v: f"{v:.6f}" if v > 1e-6 else short(v)),
            ("Minimum pressure", "min_pressure", "{:.5g}".format),
            ("Maximum relative mass error", "relative_mass_error", short),
            ("Maximum relative energy minus work error", "relative_energy_work_error", short),
            ("Maximum relative guide-field mean drift", "relative_mean_drift", short),
            ("Relative field RMS change", "relative_field_rms", lambda v: f"{v:.6f}" if v > 1e-3 else short(v)),
            ("Cell least-squares divergence RMS", "div_cell_ls_rms", short),
            ("Arithmetic-face divergence RMS", "div_face_mean_rms", short),
            ("Limited-face divergence RMS", "div_face_limited_rms", short),
        ],
        [read(f"magnetic-20261211/magnetic-{case}") for case in ("gravity", "control")],
    )
