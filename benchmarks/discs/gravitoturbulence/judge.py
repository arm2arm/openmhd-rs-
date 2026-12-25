"""Applies the checks of PROTOCOL.md: `judge.py FOLDER` with the folders a, b, c, d.

`judge.py FOLDER --longer` applies Amendment 1 to the continued runs a-long, b-long and c-long.
A run is FOLDER/a/history.tsv or FOLDER/a.tsv.gz. The first 100 / Ω of a-long are run a."""
import csv
import gzip
import sys
from pathlib import Path

SHEAR = 1.5
BETA = {"a": 10.0, "b": 10.0, "c": 20.0, "d": 10.0}


def read(folder, name, end):
    """The rows of a run up to `end`, or none."""
    places = [folder / name / "history.tsv", folder / f"{name}.tsv.gz", folder / f"{name}-long.tsv.gz"]
    path = next((path for path in places if path.exists()), None)
    if path is None:
        return []
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as file:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file, delimiter="\t")]
    rows = [row for row in rows if row["time"] <= end + 0.01]
    # A resumed run may repeat a row.
    return [row for row, after in zip(rows, rows[1:] + [None]) if after is None or after["time"] > row["time"]]


def integral(rows, value):
    return sum(
        0.5 * (value(a) + value(b)) * (b["time"] - a["time"]) for a, b in zip(rows, rows[1:])
    )


def stress(row):
    return row["reynolds"] + row["gravity"]


def judge(name, rows, start=50.0, end=100.0):
    """`start` and `end` limit the window of the balance."""
    late = [row for row in rows if 20 <= row["time"] <= end]
    first, last = late[0], late[-1]

    def change(key):
        return last[key] - first[key]

    lost = change("cooled")
    work = SHEAR * integral(late, stress)
    error = change("energy") + change("owed") + lost - change("added") - work
    checks = {"energy": (abs(error) / lost, 0.05)}
    late = [row for row in rows if start <= row["time"] <= end]
    time = late[-1]["time"] - late[0]["time"]

    def mean(value):
        return integral(late, value) / time

    pressure, pull = mean(lambda r: r["pressure"]), mean(stress)
    # γ = 5/3, so the heat is 3/2 of the pressure.
    checks["balance"] = (abs(SHEAR * pull * BETA[name] / (1.5 * pressure) - 1), 0.1)
    checks["mass"] = (max(abs(r["mass"] / rows[0]["mass"] - 1) for r in rows), 1e-9)
    print(f"run {name} to t = {rows[-1]['time']:.0f}: {rows[-1]['cells']:.0f} cells")
    print(f"  stress / pressure {pull / pressure:.4f} (expected {1 / BETA[name]:.4f}), of it"
          f" gravity {mean(lambda r: r['gravity']) / pull:.2f}")
    sound = mean(lambda r: r["sound"])
    print(f"  speed of sound {sound:.3f}, height {mean(lambda r: r['height']):.3f},"
          f" densest {max(r['densest'] for r in late):.1f}")
    if last["dust"] > 0:
        print(f"  height of the dust {mean(lambda r: r['dust_height']):.3f},"
              f" largest ratio of dust to gas {max(r['dustiest'] for r in late):.2f}")
    return checks, pull / pressure, sound


def longer(folder):
    """The last 10 cooling times of each continued run. True if one fails."""
    failed = False
    for name in "abc":
        end = 100 + 10 * BETA[name]
        rows = read(folder, f"{name}-long", end)
        if not rows or rows[-1]["time"] < end - 0.05:
            print(f"run {name}-long is not complete")
            continue
        for key, (value, limit) in judge(name, rows, end - 10 * BETA[name], end)[0].items():
            failed |= not value < limit
            print(f"  {key}: {value:.2e}, limit {limit}: {'pass' if value < limit else 'FAIL'}")
    return failed


if __name__ == "__main__":
    if sys.argv[2:] == ["--longer"]:
        sys.exit(longer(Path(sys.argv[1])))
    found, failed = {}, False
    for name in "abcd":
        rows = read(Path(sys.argv[1]), name, 100)
        if not rows or rows[-1]["time"] < 99.95:
            print(f"run {name} is not complete")
            failed = True
            continue
        checks, ratio, sound = judge(name, rows)
        found[name] = ratio, sound
        for key, (value, limit) in checks.items() if name != "d" else ():
            failed |= not value < limit
            print(f"  {key}: {value:.2e}, limit {limit}: {'pass' if value < limit else 'FAIL'}")
    if "a" in found and "b" in found:
        for i, (key, limit) in enumerate([("stress", 0.15), ("sound", 0.1)]):
            value = abs(found["a"][i] / found["b"][i] - 1)
            failed |= not value < limit
            print(f"resolution, {key}: {value:.3f}, limit {limit}: {'pass' if value < limit else 'FAIL'}")
    print("FAIL or incomplete" if failed else "PASS")
