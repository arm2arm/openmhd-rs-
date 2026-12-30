"""Tables of README.md from rows/results.json and rows/scatter.json.

tables.py                      print the tables
tables.py scatter FOLDER...    write rows/scatter.json from the histories
"""

import json
import sys
from pathlib import Path

ROWS = Path(__file__).parent / "rows"
FIRST = 200.0


def scatter(folder):
    """Spread of Q in time, and the error of its mean from the time over which Q stays alike."""
    import numpy as np

    rows = np.genfromtxt(Path(folder) / "history.tsv", names=True)
    rows = rows[rows["t"] >= FIRST]
    step, length = float(rows["t"][1] - rows["t"][0]), float(rows["t"][-1] - rows["t"][0])
    q = rows["q"] - rows["q"].mean()
    n = len(q)
    alike = np.correlate(q, q, "full")[n - 1 :] / np.arange(n, 0, -1) / q.var()
    # Integral of the correlation up to its first zero
    memory = step * float(0.5 + alike[1 : np.argmax(alike < 0)].sum())
    return {"spread": float(q.std()), "memory": memory, "error": float(q.std() * (2 * memory / length) ** 0.5)}


def name(run):
    return "-".join([run["gamma"], f"{run['tau']:g}", str(run["cells"]), str(run["seed"])])


def tables():
    results = json.loads((ROWS / "results.json").read_text())
    spread = json.loads((ROWS / "scatter.json").read_text())
    runs = [r for r in results["runs"] if r["whole"]]
    label = {"2": "2", "53": "5/3"}
    print("| γ | Ωτ | Cells | Seed | α | α/α₀ | Stored | Gap | Worst quarter | Repeated | Limits |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in runs:
        w = r["whole"]
        worst = max((part["gap"] for part in r["quarters"]), key=abs)
        good = "hold" if all(r["checks"].values()) else "FAIL"
        print(
            f"| {label[r['gamma']]} | {r['tau']:g} | {r['cells']}² | {r['seed']} | {w['alpha']:.4f} | {w['alpha_over_steady']:.3f}"
            f" | {w['stored']:+.1%} | {w['gap']:+.1%} | {worst:+.1%} | {r['repeated']:.1%} | {good} |"
        )
    print()
    print("| γ | Ωτ | Cells | Seed | Mean Q | Quarters | Spread in time | Memory | Error of the mean |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---:|")
    for r in runs:
        s = spread[name(r)]
        quarters = ", ".join(f"{part['q']:.2f}" for part in r["quarters"])
        print(
            f"| {label[r['gamma']]} | {r['tau']:g} | {r['cells']}² | {r['seed']} | {r['whole']['q']:.2f} | {quarters}"
            f" | {s['spread']:.2f} | {s['memory']:.0f}/Ω | {s['error']:.2f} |"
        )
    print()
    q = {(r["gamma"], r["tau"], r["cells"]): r["whole"]["q"] for r in runs if r["seed"] == 1}
    text = {10.0: "1.7 to 2.3", 50.0: "2.55 to 3.45"}
    print("| Check of the mean Q | Values | Limit | |")
    print("|---|---|---|---|")
    for check, good in results["between"].items():
        case, kind = check.split(" ")
        gamma, tau, *cells = case.split("-")
        tau = float(tau)
        title = f"γ = {label[gamma]}, Ωτ = {tau:g}"
        if kind == "grids":
            fine, coarse = q[gamma, tau, 512], q[gamma, tau, 256]
            row = f"{title}, 512² against 256² | {fine:.2f}, {coarse:.2f}: {fine / coarse - 1:+.1%} | 10%"
        else:
            n = int(cells[0])
            limit = text.get(tau) or f"{q['2', 10.0, n]:.2f} to {q['2', 50.0, n]:.2f}, the values at 10 and 50"
            row = f"{title}, {n}² | {q[gamma, tau, n]:.2f} | {limit}"
        print(f"| {row} | {'holds' if good else 'FAILS'} |")


if __name__ == "__main__":
    if sys.argv[1:2] == ["scatter"]:
        rows = {Path(f).name: scatter(f) for f in sys.argv[2:]}
        (ROWS / "scatter.json").write_text(json.dumps(rows, indent=1) + "\n")
    else:
        tables()
