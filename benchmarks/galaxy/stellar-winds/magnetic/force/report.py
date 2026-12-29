"""Compare the runs in which the field pushes the gas with those without a force.

python3 force/report.py --growth        growth and peak at 5 Myr with and without a force
python3 force/report.py --energy        work of the gas against the gain of the field
python3 force/report.py --gas           change of the gas near the field
python3 force/report.py --sizes         48 against 40 pc by the registered rule
python3 force/report.py --history thermal-48   growth against time

The verdict of each check is computed again as in `carried/report.py` and has to
agree with the one the run gave. A run stops the reader if it did not end. The
checks of two runs come at slightly different times, so `--history` interpolates
the one without a force."""

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("carried", HERE.parent / "carried" / "report.py")
carried = importlib.util.module_from_spec(spec)
spec.loader.exec_module(carried)
GAS = ("gas", "height_kpc", "around", "radial_rms", "vertical_rms", "thermal_J", "kinetic_J")


def read(name):
    """The checks with the work of the field, and the sums over the gas."""
    rows, field, layer, ended = [], None, {}, False
    for line in (HERE / f"{name}.txt").read_text().splitlines():
        word = line.split()
        if line.startswith("CARRIED "):
            at = word.index("high")
            field = {k: float(v) for k, v in zip(word[2:at:2], word[3:at:2])}
            field.update({k: float(v) for k, v in zip(word[at + 4 :: 2], word[at + 5 :: 2])})
        elif line.startswith("PASS "):
            good = carried.passes(field)
            if good != (word[2] == "true"):
                raise SystemExit(f"{name}: check {word[1]} disagrees with its run")
            field["growth"] = field["energy_J"] / (rows[0][0] if rows else field)["energy_J"] - 1
            rows.append((field, good))
        elif line.startswith("WORK "):
            rows[-1][0]["work"] = float(word[2])
        elif line.startswith("LAYER "):
            layer[word[1]] = {k: float(v) for k, v in zip(word[2::2], word[3::2])}
        elif line == "COMPLETE 0":
            ended = True
    if not ended or set(layer) != {"with", "without"} or rows[-1][0]["myr"] != 5.0:
        raise SystemExit(f"{name}: the run did not reach 5 Myr")
    return rows, layer


def names():
    every = (f"{model}-{size}" for model in ("thermal", "kinetic") for size in carried.SIZES)
    return [name for name in every if (HERE / f"{name}.txt").exists()]


def label(name):
    return name.replace("-", " | ")


def growth():
    print("| Model | Size (pc) | Checks passed | Growth without a force | Growth with it | Difference (points) | Peak without / with (μG) | Largest magnetic / gas pressure without / with |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |")
    for name in names():
        (rows, _), (old, _) = read(name), carried.read(name)
        a, b = old[-1][0], rows[-1][0]
        most = [max(f["ratio"] for f, _ in all_) for all_ in (old, rows)]
        print(
            f"| {label(name)} | {sum(good for _, good in rows)} of {len(rows)} | {100 * a['growth']:+.2f}% "
            f"| {100 * b['growth']:+.2f}% | {100 * (b['growth'] - a['growth']):+.2f} "
            f"| {a['peak_uG']:.2f} / {b['peak_uG']:.2f} | {most[0]:.3f} / {most[1]:.3f} |"
        )


def energy():
    print("| Model | Size (pc) | Work of the gas (10⁴³ J) | Gain of the field (10⁴³ J) | Gain / work |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for name in names():
        rows, _ = read(name)
        work = -rows[-1][0]["work"]
        gain = rows[-1][0]["energy_J"] - rows[0][0]["energy_J"]
        print(f"| {label(name)} | {work / 1e43:.3f} | {gain / 1e43:.3f} | {100 * gain / work:.0f}% |")


def gas():
    print("| Model | Size (pc) | Mass | Mean height | Turning | Radial motion | Vertical motion | Heat | Kinetic energy |")
    print("| --- | ---: |" + " ---: |" * len(GAS))
    for name in names():
        _, layer = read(name)
        change = (100 * (layer["with"][k] / layer["without"][k] - 1) for k in GAS)
        print(f"| {label(name)} | " + " | ".join(f"{x:+.4f}%" for x in change) + " |")


def sizes():
    print("| Model | Growth with a force, 48 pc | 40 pc | Difference (points) | At most 2 points |")
    print("| --- | ---: | ---: | ---: | --- |")
    for model in ("thermal", "kinetic"):
        a, b = (read(f"{model}-{size}")[0][-1][0]["growth"] for size in (48, 40))
        print(
            f"| {model} | {100 * a:+.2f}% | {100 * b:+.2f}% | {100 * (b - a):+.2f} "
            f"| {'yes' if abs(b - a) <= carried.RULE else '**no**'} |"
        )


def history(name):
    rows, (old, _) = read(name)[0], carried.read(name)
    print("| Time (Myr) | Growth without a force | Growth with it | Difference (points) |")
    print("| ---: | ---: | ---: | ---: |")
    for f, _ in rows:
        a, b = carried.between(old, f["myr"]), f["growth"]
        print(f"| {f['myr']:.2f} | {100 * a:+.2f}% | {100 * b:+.2f}% | {100 * (b - a):+.2f} |")


if __name__ == "__main__":
    task = {"--growth": growth, "--energy": energy, "--gas": gas, "--sizes": sizes, "--history": history}[sys.argv[1]]
    task(*sys.argv[2:])
