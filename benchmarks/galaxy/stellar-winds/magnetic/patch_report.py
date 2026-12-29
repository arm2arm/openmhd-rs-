"""Reduce the registered spacing and gauge cases using only archived output."""

from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "patch"
DRIVER = "d7911c435b95b37a73164cfe570fabea04203e2f56b9c5634f1874f850dad099"


def load(layout, gauge, spacing):
    name = f"{layout}-{gauge}-{str(spacing).replace('.', 'p')}"
    receipt = (ROOT / (name + ".receipt")).read_text().splitlines()
    lines = (ROOT / (name + ".log")).read_text().splitlines()
    if (DRIVER + "  solver" not in receipt or receipt[-1] != "status 0"
            or lines[-1] != "PATCH MEASURED"):
        raise ValueError(f"{name} incomplete")
    values = dict(line.split() for line in lines[:-1])
    if (values.pop("layout"), values.pop("gauge")) != (layout, gauge):
        raise ValueError(f"{name} layout")
    numbers = {k: float(v) for k, v in values.items()}
    required = {"cells", "core", "vector_l1", "energy_ratio", "spacing_pc"}
    required.update(f"{p}_{s}" for p in ("analytic", "fit")
                    for s in ("peak_uG", "ls_l1", "ls_max", "face_l1", "face_max"))
    if (set(numbers) != required or len(lines) != len(required) + 3 or
            not all(isfinite(x) and x >= 0 for x in numbers.values())
            or numbers["spacing_pc"] != spacing or not 0 < numbers["core"] < numbers["cells"]):
        raise ValueError(f"{name} data")
    return numbers


def passed(r):
    return (abs(r["fit_peak_uG"] / 0.1 - 1) <= 0.01 and r["vector_l1"] <= 0.1
            and abs(r["energy_ratio"] - 1) <= 0.1
            and max(r["fit_ls_l1"], r["fit_face_l1"]) <= 0.1)


if __name__ == "__main__":
    print("| Mesh | pc | Potential | Peak (μG) | Vector L1 | Energy ratio | Gradient L1 | Face L1 | Local screen |")
    print("|:---|---:|:---|---:|---:|---:|---:|---:|:---|")
    for layout in ("regular", "jitter"):
        for spacing in (40, 20, 10, 5, 2.5, 1.25):
            a, b = [load(layout, gauge, spacing) for gauge in ("vertical", "radial")]
            for k in a:
                if (k.startswith("analytic_") or k in ("cells", "core")) and a[k] != b[k]:
                    raise ValueError("the two gauges used different samples")
            for label, row in (("vertical", a), ("radial", b)):
                print(f"| {layout} | {spacing} | {label} | {row['fit_peak_uG']:.6g} "
                      f"| {row['vector_l1']:.4g} | {row['energy_ratio']:.5g} "
                      f"| {row['fit_ls_l1']:.3g} | {row['fit_face_l1']:.3g} "
                      f"| {'pass' if passed(row) else 'FAIL'} |")
