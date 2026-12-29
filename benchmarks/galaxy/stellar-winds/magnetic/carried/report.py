"""Check every limit of the runs with a carried field from their logs and print tables.

python3 carried/report.py thermal-48      the checks of one run
python3 carried/report.py --growth        growth at 5 Myr for every run with a log
python3 carried/report.py --sizes         48 against 40 pc by the registered rule
python3 carried/report.py --history thermal   growth against time for one galaxy

The verdict of each check is computed again from the printed measurements and
has to agree with the one the run gave. Only values between two checks of
another run are interpolated, linearly in time."""

import sys
from pathlib import Path

HERE = Path(__file__).parent
SIZES = (100, 48, 40)
RULE = 0.02


def passes(f):
    return (
        f["failed"] == 0
        and f["gradient_l1"] <= 0.1
        and f["face_l1"] <= 0.1
        and f["strong"] <= 0.01
        and abs(f["mass_change"]) < 1e-11
    )


def read(name):
    rows, field, same, ended = [], None, None, False
    for line in (HERE / f"{name}.txt").read_text().splitlines():
        word = line.split()
        if line.startswith("CARRIED "):
            at = word.index("high")
            field = {k: float(v) for k, v in zip(word[2:at:2], word[3:at:2])}
            field["high"] = [float(v) for v in word[at + 1 : at + 4]]
            field.update({k: float(v) for k, v in zip(word[at + 4 :: 2], word[at + 5 :: 2])})
        elif line.startswith("PASS "):
            good = passes(field)
            if good != (word[2] == "true"):
                raise SystemExit(f"{name}: check {word[1]} disagrees with its run")
            field["growth"] = field["energy_J"] / (rows[0][0] if rows else field)["energy_J"] - 1
            rows.append((field, good))
            field = None
        elif line.startswith("GAS same "):
            same = word[2] == "true"
        elif line == "COMPLETE 0":
            ended = True
    if not ended or same is None or rows[-1][0]["myr"] != 5.0:
        raise SystemExit(f"{name}: the run did not reach 5 Myr")
    return rows, same


def have(model):
    return [size for size in SIZES if (HERE / f"{model}-{size}.txt").exists()]


def between(rows, time):
    for (a, _), (b, _) in zip(rows, rows[1:]):
        if a["myr"] <= time <= b["myr"]:
            part = (time - a["myr"]) / (b["myr"] - a["myr"])
            return a["growth"] + part * (b["growth"] - a["growth"])
    raise SystemExit(f"no check around {time} Myr")


def table(name):
    print("| Time (Myr) | Cells | Energy (10⁴³ J) | Growth | Peak (μG) | Around the axis | Beyond 0.6 / 1 kpc from the plane | Magnetic / gas pressure | Divergence, fit / faces | Pass |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- |")
    for f, good in read(name)[0]:
        print(
            f"| {f['myr']:.2f} | {int(f['cells']):,} | {f['energy_J'] / 1e43:.4f} | {100 * f['growth']:+.2f}% "
            f"| {f['peak_uG']:.4f} | {100 * f['toroidal']:.2f}% | {100 * f['high'][0]:.4f}% / {100 * f['high'][1]:.5f}% "
            f"| {f['ratio']:.4f} | {f['gradient_l1']:.4f} / {f['face_l1']:.4f} | {'yes' if good else '**no**'} |"
        )


def growth():
    print("| Model | Size (pc) | Checks passed | Same gas | Growth at 5 Myr | Peak (μG) | Around the axis | Largest magnetic / gas pressure at any check |")
    print("| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |")
    for model in ("thermal", "kinetic"):
        for size in have(model):
            rows, same = read(f"{model}-{size}")
            f = rows[-1][0]
            print(
                f"| {model} | {size} | {sum(good for _, good in rows)} of {len(rows)} | {'yes' if same else '**no**'} "
                f"| {100 * f['growth']:+.2f}% | {f['peak_uG']:.4f} | {100 * f['toroidal']:.2f}% "
                f"| {max(f['ratio'] for f, _ in rows):.4f} |"
            )


def sizes():
    print("| Model | Growth, 48 pc | Growth, 40 pc | Difference (points) | At most 2 points |")
    print("| --- | ---: | ---: | ---: | --- |")
    for model in ("thermal", "kinetic"):
        a, b = (read(f"{model}-{size}")[0][-1][0]["growth"] for size in (48, 40))
        print(
            f"| {model} | {100 * a:+.2f}% | {100 * b:+.2f}% | {100 * (b - a):+.2f} "
            f"| {'yes' if abs(b - a) <= RULE else '**no**'} |"
        )


def history(model):
    found = have(model)
    base = 48 if 48 in found else found[0]
    runs = {size: read(f"{model}-{size}")[0] for size in found}
    print("| Time (Myr) | " + " | ".join(f"{size} pc" for size in found) + " |")
    print("| ---: |" + " ---: |" * len(found))
    for f, _ in runs[base]:
        values = (f["growth"] if size == base else between(runs[size], f["myr"]) for size in found)
        print(f"| {f['myr']:.2f} | " + " | ".join(f"{100 * v:+.2f}%" for v in values) + " |")


if __name__ == "__main__":
    task = sys.argv[1]
    if task == "--growth":
        growth()
    elif task == "--sizes":
        sizes()
    elif task == "--history":
        history(sys.argv[2])
    else:
        table(task)
