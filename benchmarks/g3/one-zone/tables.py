"""Rebuilds the tables of README.md from measured.txt: `tables.py accuracy`, `checks` or `particles`.

measured.txt holds what `cargo test --release -p galaxy-ism -- --nocapture --test-threads=1` prints. The tests compare the
program with reference/, which oracle.py computes on its own, and fail if a limit is missed.
"""

import re
import sys
from pathlib import Path

TEXT = Path(__file__).with_name("measured.txt").read_text()


def find(pattern):
    return re.search(pattern, TEXT, re.MULTILINE).groups()


def accuracy():
    for name, case in [
        ("Hot gas relaxes under supernova heating (`IS-O01`)", "O01"), ("Hot gas condenses into clouds (`IS-O02`)", "O02"),
        ("Clouds inside gas of 20,000 K (`IS-O03`)", "O03"), ("Clouds inside heated gas (`IS-O04-SYN`)", "O04"),
        ("Exponential cooling (`IS-L01`)", "L01"), ("Cooling to an equilibrium (`IS-L02`)", "L02 cooling"),
        ("Heating to an equilibrium (`IS-L02`)", "L02 heating"),
    ]:
        errors, order = find(rf"^{case}: errors (.+) order (\S+)$")
        assert float(errors.split()[-1]) <= 1e-3 and float(order) >= 0.9
        yield name, errors.split()[-1], order


def checks():
    ions, gross, temperature = find(r"^ions (\S+), cooling and heating (\S+), temperature from energy (\S+)$")
    yield "Cooling and ionization coefficients", *find(r"^coefficients: largest relative error (\S+)$"), "1e-10"
    yield "Ion densities", ions, "1e-10"
    yield "Gross cooling and heating", gross, "1e-10"
    yield "Temperature recovered from the energy", temperature, "1e-10"
    event = find(r"^O06: event time errors .* (\S+) of the first step$")[0]
    yield "Time at which star formation ends (`IS-O06`)", f"{event} of the first step", "1e-3"


def particles():
    for mass in ("0.5", "0.25", "0.125"):
        stars, error, smooth, variance = find(rf"^particle mass {mass}: stars (\S+) \+- (\S+), smooth (\S+), variance (\S+)$")
        assert abs(float(stars) - float(smooth)) <= 5 * float(error) + 0.01 * float(smooth)
        yield mass, stars, error, f"{float(variance):.4f}"


for row in {"accuracy": accuracy, "checks": checks, "particles": particles}[sys.argv[1]]():
    print("| " + " | ".join(row) + " |")
