"""Damping between cells: the choice of its strengths, tests, and the galaxies.

python3 damping/report.py --scan      strengths of the damping, in gas at rest and in fields that change
python3 damping/report.py --rest      gas at rest in a field without a force
python3 damping/report.py --shock     errors behind the shock at the end
python3 damping/report.py --growth    galaxies: growth and peak at 5 Myr with heat, and with damping
python3 damping/report.py --energy    galaxies: where the work of the gas goes, and the error of the balance
python3 damping/report.py --gas       galaxies: change of the gas near the field

Checks and balance of the galaxies are computed again as in `heat/report.py`."""

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).parent


def load(folder):
    spec = importlib.util.spec_from_file_location(folder, HERE.parent / folder / "report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


heat, study = load("heat"), load("shock")
LIMIT = 0.02


def runs(folder, name):
    before, study.HERE = study.HERE, HERE.parent / folder
    found = study.runs(name)
    study.HERE = before
    return found


def at_rest(rows, crossings=None):
    """Crossings, speed and error of the field, at the end or at one time."""
    rows = [r for r in rows if r[0] == "REST"]
    row = rows[-1] if crossings is None else next(r for r in rows if r[2] == str(crossings))
    return int(row[2]), float(row[6]), float(row[8])


def behind(rows):
    """Errors behind the shock at the end: gas pressure, and motion across."""
    row = next(r for r in rows if r[:3] == ["PLATEAU", "time", "0.6"])
    return tuple(float(row[row.index(word) + 1]) for word in ("pressure", "across_v"))


def scan():
    print("| Damping of motion | of the potential | Speed, ratio 0.06 | Speed, ratio 0.5 | Error of the field, ratio 0.5 | Strings | Ring | Sheet |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    found = runs("damping", "scan")
    keys = sorted({name.split("-", 1)[1] for name in found if name.startswith("rest500-")}, key=lambda k: [float(x[1:]) for x in k.split("-")])
    for key in keys:
        weak, strong = at_rest(found[f"rest060-{key}"]), at_rest(found[f"rest500-{key}"])
        motion, potential = (x[1:] for x in key.split("-"))
        first = (100 * float(found[f"{case}24-{key}"][0][2].strip("[],")) for case in ("strings", "ring", "sheet"))
        print(f"| {motion} | {potential} | {weak[1]:.4f} | {strong[1]:.4f} | {100 * strong[2]:.1f}% | " + " | ".join(f"{x:.1f}%" for x in first) + " |")


def rest():
    print("| Case | Magnetic / gas pressure | Crossings | Speed at 40 crossings | at the end | with heat, no damping | Error of the field, first / end |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    unit, wide, old = runs("damping", "unit"), runs("damping", "scan"), runs("shock", "rest")
    cases = [
        ("16³ cells", 0.06, unit["rest060"], "r060-1"),
        ("16³ cells", 0.5, unit["rest500"], "r500-1"),
        ("24³ cells", 0.5, unit["fine500"], "fine-1"),
        ("nearly regular first mesh", 0.5, unit["regular500"], "regular-1"),
        ("mesh at rest", 0.5, unit["fixed500"], "fixed-1"),
        ("12³ cells", 0.5, wide["restlong-v1-a0.03"], None),
        ("16³ cells", 1, wide["rest1000-v1-a0.03"], None),
        ("16³ cells", 2, wide["rest2000-v1-a0.03"], None),
        ("16³ cells", 4, wide["rest4000-v1-a0.03"], None),
    ]
    for label, ratio, rows, before in cases:
        end = at_rest(rows)
        was = "not run"
        if before:
            last = at_rest(old[before])
            was = f"{last[1]:.4f}" + (f" at {last[0]}" if last[0] != end[0] else "")
        print(f"| {label} | {ratio} | {end[0]} | {at_rest(rows, 40)[1]:.4f} | {end[1]:.4f} | {was} | {100 * at_rest(rows, 0)[2]:.1f}% / {100 * end[2]:.1f}% |")


def shock():
    print("| First mesh | Cells along x | Gas pressure, force alone | with heat | with damping | Motion across, force alone | with heat | with damping |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    unit, old = runs("damping", "unit"), runs("shock", "shock")
    for label, new, before, sizes in (("uneven", "shock", "base", (96, 192, 288, 384)), ("nearly regular", "regular", "regular", (384,))):
        for cells in sizes:
            three = [old.get(f"{before}-{cells}-{h}") for h in (0, 1)] + [unit[f"{new}{cells}"]]
            three = [behind(rows) if rows else None for rows in three]
            press = [f"{100 * x[0]:+.1f}%" if x else "not run" for x in three]
            across = [f"{x[1]:.4f}" if x else "not run" for x in three]
            print(f"| {label} | {cells} | " + " | ".join(press + across) + " |")


def galaxies():
    """Runs with damping, each next to the run with heat."""
    for name in ("thermal-100", "thermal-48", "kinetic-48"):
        if not (HERE / f"{name}.txt").exists():
            continue
        old, _ = heat.read(name)
        folder, heat.HERE = heat.HERE, HERE
        rows, layer = heat.read(name)
        heat.HERE = folder
        yield heat.force.label(name), old, rows, layer


def growth():
    print("| Model | Size (pc) | Checks passed | Growth with heat | with damping | Difference (points) | Peak, with heat / with damping (μG) | Largest magnetic / gas pressure |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |")
    for label, old, rows, _ in galaxies():
        a, b = old[-1][0], rows[-1][0]
        change = b["growth"] - a["growth"]
        if abs(change) > LIMIT:
            raise SystemExit(f"{label}: the growth changed by more than {LIMIT}")
        most = [max(f["ratio"] for f, _ in all_) for all_ in (old, rows)]
        print(
            f"| {label} | {sum(good for _, good in rows)} of {len(rows)} | {100 * a['growth']:+.2f}% | {100 * b['growth']:+.2f}% "
            f"| {100 * change:+.2f} | {a['peak_uG']:.2f} / {b['peak_uG']:.2f} | {most[0]:.3f} / {most[1]:.3f} |"
        )


def energy():
    print("| Model | Size (pc) | Net heat with heat only (10⁴³ J) | with damping | Part of the heat of the gas | Gain of the field (10⁴³ J) | Largest error of the balance |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for label, old, rows, layer in galaxies():
        a, b = old[-1][0], rows[-1][0]
        gain = b["energy_J"] - rows[0][0]["energy_J"]
        print(
            f"| {label} | {a['heat'] / 1e43:.3f} | {b['heat'] / 1e43:.1f} | {100 * b['heat'] / layer['with']['thermal_J']:.3f}% "
            f"| {gain / 1e43:.3f} | {max(f['error'] for f, _ in rows):.0e} |"
        )


def gas():
    print("| Model | Size (pc) | Mass | Mean height | Turning | Radial motion | Vertical motion | Heat | Kinetic energy |")
    print("| --- | ---: |" + " ---: |" * len(heat.force.GAS))
    for label, _, _, layer in galaxies():
        change = (100 * (layer["with"][k] / layer["without"][k] - 1) for k in heat.force.GAS)
        print(f"| {label} | " + " | ".join(f"{x:+.4f}%" for x in change) + " |")


if __name__ == "__main__":
    tasks = {"--scan": scan, "--rest": rest, "--shock": shock, "--growth": growth, "--energy": energy, "--gas": gas}
    tasks[sys.argv[1]]()
