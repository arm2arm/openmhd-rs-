"""Check every limit of the settled runs from their logs and print a table.

python3 settled/report.py thermal-48-graded     the checks of one run
python3 settled/report.py --decision            the sizes with a graded limit

The verdict of each check is computed again from the printed measurements and
has to agree with the one the run gave."""

import sys
from pathlib import Path

HERE = Path(__file__).parent
SHAPE = ("over", "singular", "opposite", "long", "failed_fits")


def passes(field, mass):
    f = {key: float(value) for key, value in field.items()}
    return (
        all(f[key] == 0 for key in SHAPE)
        and abs(f["analytic_peak_uG"] / 0.1 - 1) <= 0.01
        and abs(f["peak_uG"] / 0.1 - 1) <= 0.01
        and f["vector_l1"] <= 0.1
        and 0.9 <= f["energy_ratio"] <= 1.1
        and f["pressure_ratio"] < 1
        and f["leakage"] < 0.01
        and f["gradient_l1"] <= 0.1
        and f["face_l1"] <= 0.1
        and abs(mass) <= 1e-11
    )


def read(name):
    rows, time, field, mass, ended = [], None, None, None, False
    for line in (HERE / f"{name}.txt").read_text().splitlines():
        word = line.split()
        if line.startswith("TIME "):
            time = dict(zip(word[2:12:2], word[3:13:2]))
            mass = float(word[word.index("mass_change") + 1])
        elif line.startswith("FIELD "):
            field = dict(zip(word[2::2], word[3::2]))
        elif line.startswith("PASS "):
            good = passes(field, mass)
            if good != (word[2] == "true"):
                raise SystemExit(f"{name}: check {word[1]} disagrees with its run")
            rows.append((time, field, good))
            time = field = mass = None
        elif line == "COMPLETE 0":
            ended = True
    if not ended or float(rows[-1][0]["myr"]) != 5.0:
        raise SystemExit(f"{name}: the run did not reach 5 Myr")
    return rows


def table(name):
    print("| Time (Myr) | Cells | Mean / largest (pc) | Peak (μG) | Magnetic / gas pressure | Vector error | Failed fits | Pass |")
    print("| ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |")
    for time, field, good in read(name):
        print(
            f"| {float(time['myr']):.2f} | {int(time['cells']):,} "
            f"| {float(time['mean_pc']):.1f} / {float(time['largest_pc']):.0f} "
            f"| {float(field['peak_uG']):.4f} | {float(field['pressure_ratio']):.4f} "
            f"| {100 * float(field['vector_l1']):.1f}% | {field['failed_fits']} "
            f"| {'yes' if good else '**no**'} |"
        )


def decision():
    print("| Size (pc) | Model | Checks passed | Vector error, start → 5 Myr (largest) | Largest cell at any check (pc) | Cells, start → 5 Myr |")
    print("| ---: | --- | ---: | --- | ---: | --- |")
    for size in (48, 40):
        for model in ("thermal", "kinetic"):
            rows = read(f"{model}-{size}-graded")
            error = [100 * float(field["vector_l1"]) for _, field, _ in rows]
            cells = [int(time["cells"]) for time, _, _ in rows]
            largest = max(float(time["largest_pc"]) for time, _, _ in rows)
            print(
                f"| {size} | {model} | {sum(good for *_, good in rows)} of {len(rows)} "
                f"| {error[0]:.1f}% → {error[-1]:.1f}% ({max(error):.1f}%) | {largest:.0f} "
                f"| {cells[0]:,} → {cells[-1]:,} |"
            )


if __name__ == "__main__":
    decision() if sys.argv[1] == "--decision" else table(sys.argv[1])
