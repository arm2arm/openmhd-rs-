"""Check the centered discrete divergence symbol on the Cartesian initial grids."""
import argparse
import json
import math
from pathlib import Path

SIDES = (8, 16, 24, 32)
OPS = ("linear", "mean", "limited")
LIMIT = 2e-12


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expected_rms(n):
    # For q = n sin(2 pi k / n), the two transverse components span
    # q normal to the guide. Compute |q x k| / |k| to avoid cancellation.
    x, y, z = (math.pi*k/n for k in (1, 2, 3))
    attenuation = math.prod(math.sin(t)/t for t in (x, y, z))
    a, b, c = (n*math.sin(2*t) for t in (x, y, z))
    perpendicular = math.hypot(3*b-2*c, c-3*a, 2*a-b)/math.sqrt(14)
    return 0.1*attenuation*perpendicular/math.sqrt(2)


def review(n, text):
    lines = text.splitlines()
    require(n in SIDES and len(lines) == 7, "unexpected size or records")
    head = lines[0].split()
    require(head[:3] == ["STATE", str(n), str(n**3)], "wrong grid")
    error, drift = map(float, head[3:])
    require(0 <= error < math.inf and 0 <= drift <= LIMIT, "field error or harmonic mean")
    result = dict(field_rms=error, mean_max=drift, symbol=expected_rms(n))
    for j, field in enumerate(("analytic", "projected")):
        result[field] = {}
        for k, op in enumerate(OPS):
            row = lines[1+3*j+k].split()
            require(row[:3] == ["DIV", field, op], "missing field or operator")
            peak, rms, integral = map(float, row[3:])
            require(0 <= rms <= peak < math.inf and abs(integral) <= LIMIT, "divergence statistics")
            if field == "analytic" and op in ("linear", "mean"):
                require(abs(rms-result["symbol"]) <= LIMIT, "discrete symbol")
            result[field][op] = dict(peak=peak, rms=rms, integral=integral)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("side", type=int, choices=SIDES)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.side, args.log.read_text()), allow_nan=False, sort_keys=True))
