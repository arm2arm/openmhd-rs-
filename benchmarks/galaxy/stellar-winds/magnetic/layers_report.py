"""Replay the three-layout local screen. A solver failure is never a measured pass."""

from math import isfinite
from pathlib import Path

from patch_report import passed


ROOT = Path(__file__).resolve().parent / "layers"
DRIVER = "65b21ae65f03b82be8f8066d41ce493594f65e8dbf25556e6d9cc19643c6ad90"
LAYOUTS = ("regular", "columns", "perturbed")


def load(layout, dx, dz):
    name = f"{layout}-{dx}-{dz}"
    receipt = (ROOT / (name + ".receipt")).read_text().splitlines()
    lines = (ROOT / (name + ".log")).read_text().splitlines()
    if (DRIVER + "  solver" not in receipt or
            lines[:3] != [f"layout {layout}", f"horizontal_pc {dx}", f"vertical_pc {dz}"]):
        raise ValueError(f"{name} binary or layout")
    if len(lines) >= 4 and lines[3].startswith("REJECT "):
        reason = lines[3][7:]
        if not reason or receipt[-1] != "status 1" or lines[4:] not in ([], [f'Error: "{reason}"']):
            raise ValueError(f"{name} inconsistent rejection")
        return reason
    if receipt[-1] != "status 0" or lines[-1] != "PATCH MEASURED":
        raise ValueError(f"{name} incomplete")
    values = {k: float(v) for k, v in (line.split() for line in lines[3:-1])}
    fields = {"cells", "core", "vector_l1", "energy_ratio"}
    fields.update(f"{p}_{s}" for p in ("analytic", "fit")
                  for s in ("peak_uG", "ls_l1", "ls_max", "face_l1", "face_max"))
    if (set(values) != fields or len(lines) != len(fields) + 4
            or not all(isfinite(x) and x >= 0 for x in values.values())
            or values["cells"] != 256 * (300 // dz + 12)
            or not 0 < values["core"] < values["cells"] or not values["core"].is_integer()):
        raise ValueError(f"{name} malformed measurement")
    return values


def main():
    choices = []
    print("| xy × z (pc) | Layout | Peak (μG) | Vector L1 | Energy ratio | Gradient L1 | Face L1 | Local screen |")
    print("|:---|:---|---:|---:|---:|---:|---:|:---|")
    for dx in (40, 60, 80, 100):
        for dz in (5, 10):
            allowed = True
            for layout in LAYOUTS:
                row = load(layout, dx, dz)
                prefix = f"| {dx} × {dz} | {layout} |"
                if isinstance(row, str):
                    print(f"{prefix} — | — | — | — | — | REJECT {row} |")
                    allowed = False
                else:
                    ok = passed(row)
                    allowed &= ok
                    print(f"{prefix} {row['fit_peak_uG']:.6g} | {row['vector_l1']:.4g} "
                          f"| {row['energy_ratio']:.5g} | {row['fit_ls_l1']:.3g} "
                          f"| {row['fit_face_l1']:.3g} | {'pass' if ok else 'FAIL'} |")
            if allowed:
                choices.append((dx * dx * dz, dx, dz))
    print()
    if choices:
        _, dx, dz = max(choices)
        print(f"{len(choices)} of 8 spacings pass all three layouts. The largest passing volume has {dx} × {dz} pc spacing.")
    else:
        print("None of the eight spacings passes all three layouts.")


if __name__ == "__main__":
    main()
