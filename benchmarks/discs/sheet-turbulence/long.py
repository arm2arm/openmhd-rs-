"""Verdict of LONG.md.

long.py OUT.json FOLDER...    folders of A are named TAU-256-SEED, those of B fine-512 and fine-1024
"""

import json
import sys
from pathlib import Path

import numpy as np

from judge import LIMITS, measure


def judge(folder):
    name = Path(folder).name
    rows = np.genfromtxt(Path(folder) / "history.tsv", names=True)
    end = float(rows["t"][-1])
    first, last, tau = {"fine-512": (100.0, 200.0, 10), "fine-1024": (50.0, 150.0, 10)}.get(
        name, (300.0, 1500.0, int(name.split("-")[0]) if name[0].isdigit() else None)
    )
    whole = measure(rows, 2.0, tau, first, last)
    again = sum(rows[k][-1] for k in ("halved", "repaired") if k in rows.dtype.names)
    out = {
        "name": name,
        "tau": tau,
        "end": end,
        "steps": int(rows["steps"][-1]),
        "repeated": float(again / rows["steps"][-1]),
        "open": float(rows["open"].max()),
        "whole": whole,
        "checks": {"complete": whole is not None},
    }
    if whole:
        checks = {"open": out["open"] <= LIMITS["open"], "repeated": out["repeated"] <= LIMITS["repeated"]}
        if not name.startswith("fine"):
            checks["gap"] = abs(whole["gap"]) <= LIMITS["gap"]
            checks["stored"] = abs(whole["stored"]) <= LIMITS["stored"]
            checks["alpha"] = abs(whole["alpha_over_steady"] - 1) <= LIMITS["alpha"]
        out["checks"].update(checks)
    return out


def main():
    runs = [judge(folder) for folder in sys.argv[2:]]
    done = {r["name"]: r["whole"]["q"] for r in runs if r["whole"]}
    means, checks = {}, {}
    for tau in (10, 20, 50):
        q = [done[f"{tau}-256-{seed}"] for seed in range(1, 5) if f"{tau}-256-{seed}" in done]
        if len(q) == 4:
            means[tau] = {"q": float(np.mean(q)), "error": float(np.std(q, ddof=1) / 2)}
    if 10 in means:
        checks["Q at 10, 256²"] = 1.7 <= means[10]["q"] <= 2.3
    if 50 in means:
        checks["Q at 50, 256²"] = 2.55 <= means[50]["q"] <= 3.45
    if {10, 50} <= set(means):
        error = float(np.hypot(means[10]["error"], means[50]["error"]))
        rise = (means[50]["q"] - means[10]["q"]) / error
        checks[f"Q at 50 less Q at 10: {rise:.1f} standard errors"] = rise > 2
    if "fine-1024" in done:
        checks["Q at 10, 1024²"] = 1.7 <= done["fine-1024"] <= 2.3
        ratio = done["fine-1024"] / done["fine-512"]
        checks[f"Q at 10, 1024² over 512²: {ratio:.3f}"] = abs(ratio - 1) <= 0.10
    result = {"runs": runs, "means": means, "checks": checks}
    Path(sys.argv[1]).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print("run            end    alpha  /steady     Q  stored     gap  repeated  failed")
    for r in runs:
        w = r["whole"]
        if not w:
            print(f"{r['name']:12}{r['end']:6.0f}  not finished")
            continue
        failed = [key for key, good in r["checks"].items() if not good]
        print(
            f"{r['name']:12}{r['end']:6.0f} {w['alpha']:8.4f} {w['alpha_over_steady']:8.3f} {w['q']:5.2f}"
            f" {w['stored']:+7.3f} {w['gap']:+7.3f} {r['repeated']:9.2%}  {' '.join(failed) or '-'}"
        )
    for tau, mean in means.items():
        print(f"mean Q at {tau}: {mean['q']:.2f} +- {mean['error']:.2f}")
    for name, good in checks.items():
        print(f"{name}: {'holds' if good else 'FAILS'}")


if __name__ == "__main__":
    main()
