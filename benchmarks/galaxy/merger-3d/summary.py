"""Stage 3 of PROTOCOL.md: does the isolated galaxy keep its disk?

usage: summary.py HISTORY...     history.tsv files of isolated galaxies

The histories hold eight decimals, so mass and metals are only checked to 1e-7
here. The test in `crates/galaxy-sim/tests/system.rs` applies the limit of 1e-10.

Needs only the standard library. Fails if a galaxy that reached 1 Gyr breaks a limit.
"""

import csv
import sys

RADIUS, HEIGHT, MOMENTUM, END = 0.20, 0.50, 1e-3, 1.0


def judge(path):
    with open(path) as file:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file, delimiter="\t")]
    first, last = rows[0], rows[-1]
    change = lambda key: max(abs(row[key] / first[key] - 1) for row in rows)
    mass = lambda row: row["gas"] + row["young_mass"]
    checks = [
        ("half-mass radius of the old stars", change("radius"), RADIUS),
        ("half-mass height of the old stars", change("height"), HEIGHT),
        ("net over absolute momenta", max(row["drift"] for row in rows), MOMENTUM),
        ("metals without those of new stars", change("metals"), 1e-7),
        ("gas and new stars", max(abs(mass(row) / mass(first) - 1) for row in rows), 1e-7),
    ]
    print(f"{path}: {last['gyr']:.3f} Gyr in {last['steps']:.0f} steps, {last['seconds']:.0f} s in the last job")
    for name, value, limit in checks:
        print(f"  largest change of {name}: {value:.3g} (limit {limit:g}) {'pass' if value <= limit else 'FAIL'}")
    formed = last["young_mass"]
    print(f"  stars formed: {formed:.4f}e10 solar masses, {formed / mass(first):.1%} of the gas")
    for start in range(0, round(last["gyr"] * 10)):
        part = [row["sfr"] for row in rows if start / 10 < row["gyr"] - 1e-9 <= (start + 1) / 10]
        print(f"    {start / 10:.1f}-{(start + 1) / 10:.1f} Gyr: {sum(part) / len(part):.2f} solar masses per year")
    drift = (last["budget"] - first["budget"]) / abs(first["energy"])
    print(f"  energy not explained by the ledger: {drift:+.2%}; added by the floor: {last['added'] / abs(first['energy']):.2%}")
    print(f"  cell steps without cooling: {last['refused']:.0f}, clouds mixed: {last['mixed']:.0f}")
    done = last["gyr"] >= END - 1e-6
    good = all(value <= limit for _, value, limit in checks)
    print("  VERDICT", ("pass" if good else "FAIL") if done else "not finished")
    return good or not done


if __name__ == "__main__":
    results = [judge(path) for path in sys.argv[1:]]
    sys.exit(not all(results))
