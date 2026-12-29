"""Compare the runs in which the field also warms the gas with those of the force alone.

python3 heat/report.py --growth        growth and peak at 5 Myr with the force alone and with heat
python3 heat/report.py --energy        where the work of the gas goes, and the largest error of the balance
python3 heat/report.py --gas           change of the gas near the field
python3 heat/report.py --same LOG      stop unless LOG has the numbers of force/thermal-100.txt

The verdict of each check is computed again as in `carried/report.py` and has to
agree with the one the run gave. The balance of every check has to hold too."""

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("force", HERE.parent / "force" / "report.py")
force = importlib.util.module_from_spec(spec)
spec.loader.exec_module(force)
BALANCE = 1e-7


def read(name):
    """The checks of a run, each with its heat and the error of the balance."""
    folder, force.HERE = force.HERE, HERE
    rows, layer = force.read(name)
    force.HERE = folder
    text = (HERE / f"{name}.txt").read_text().splitlines()
    heat = [[float(x) for x in line.split()[2:]] for line in text if line.startswith("HEAT ")]
    if len(heat) != len(rows):
        raise SystemExit(f"{name}: a check has no heat")
    first = rows[0][0]["energy_J"]
    for (field, _), (given, taken, waiting) in zip(rows, heat):
        field["heat"] = given - taken
        field["given"], field["taken"] = given, taken
        gain = field["energy_J"] - first
        field["error"] = abs(gain + field["work"] + given - taken + waiting) / field["energy_J"]
        if field["error"] > BALANCE:
            raise SystemExit(f"{name}: the energy does not balance at {field['myr']} Myr")
    return rows, layer


def names():
    every = (f"{model}-{size}" for model in ("thermal", "kinetic") for size in force.carried.SIZES)
    return [name for name in every if (HERE / f"{name}.txt").exists()]


def growth():
    print("| Model | Size (pc) | Checks passed | Growth, force alone | Growth with heat | Difference (points) | Peak, force alone / with heat (μG) | Largest magnetic / gas pressure |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |")
    for name in names():
        (rows, _), (old, _) = read(name), force.read(name)
        a, b = old[-1][0], rows[-1][0]
        most = [max(f["ratio"] for f, _ in all_) for all_ in (old, rows)]
        print(
            f"| {force.label(name)} | {sum(good for _, good in rows)} of {len(rows)} | {100 * a['growth']:+.2f}% "
            f"| {100 * b['growth']:+.2f}% | {100 * (b['growth'] - a['growth']):+.2f} "
            f"| {a['peak_uG']:.2f} / {b['peak_uG']:.2f} | {most[0]:.3f} / {most[1]:.3f} |"
        )


def energy():
    print("| Model | Size (pc) | Work of the gas (10⁴³ J) | Gain of the field | Net heat | Heat given / taken (10⁴³ J) | Largest error of the balance |")
    print("| --- | ---: | ---: | ---: | ---: | --- | ---: |")
    for name in names():
        rows, _ = read(name)
        end = rows[-1][0]
        work = -end["work"]
        gain = end["energy_J"] - rows[0][0]["energy_J"]
        print(
            f"| {force.label(name)} | {work / 1e43:.3f} | {100 * gain / work:.1f}% | {100 * end['heat'] / work:.1f}% "
            f"| {end['given'] / 1e43:.3f} / {end['taken'] / 1e43:.3f} | {max(f['error'] for f, _ in rows):.0e} |"
        )


def gas():
    print("| Model | Size (pc) | Mass | Mean height | Turning | Radial motion | Vertical motion | Heat | Kinetic energy |")
    print("| --- | ---: |" + " ---: |" * len(force.GAS))
    for name in names():
        _, layer = read(name)
        change = (100 * (layer["with"][k] / layer["without"][k] - 1) for k in force.GAS)
        print(f"| {force.label(name)} | " + " | ".join(f"{x:+.4f}%" for x in change) + " |")


def same(log):
    kinds = ("CARRIED ", "PASS ", "WORK ", "LAYER ")

    def numbers(path):
        lines = Path(path).read_text().splitlines()
        return [line.split(" seconds ")[0] for line in lines if line.startswith(kinds)]

    if numbers(log) != numbers(HERE.parent / "force" / "thermal-100.txt"):
        raise SystemExit(f"{log} has other numbers")
    print("the same numbers")


if __name__ == "__main__":
    task = {"--growth": growth, "--energy": energy, "--gas": gas, "--same": same}[sys.argv[1]]
    task(*sys.argv[2:])
