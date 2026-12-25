"""Print result tables of RESULTS.md from the committed evidence.

usage: tables.py brio | vortex | checks | measurements
"""

import json
import math
import sys


def load(name):
    with open(f"evidence/{name}.json", encoding="utf-8") as file:
        return json.load(file)


def brio():
    """Largest differences, rounded upwards."""
    for name, time in (("short", "0.01"), ("full", "0.1")):
        pairs = load("mac-brio-v1")["groups"][name]["on_off"].values()
        cells = []
        for field in ("rho", "p", "vx", "by"):
            largest = max(pair["scaled_l1"][field] for pair in pairs)
            power = math.floor(math.log10(largest))
            cells.append(f"{math.ceil(largest / 10 ** (power - 2)) / 100:.2f}e{power}")
        print(f"| $t={time}$ | {len(pairs)} | " + " | ".join(cells) + " |")


def vortex(runs):
    for name, run in zip(("fixed (1580)", "rigid-rest (1581)"), runs):
        numbers = [run[key] for key in ("elapsed_simulation_time", "min_density", "min_pressure", "injected")]
        print(f"| {name} | {run['steps']} | " + " | ".join(f"{number:.7g}" for number in numbers) + " |")


def checks(runs):
    for name in sorted(runs[0]["checks"]):
        print(f"| {name} | " + " | ".join("pass" if run["checks"][name] else "fail" for run in runs) + " |")


def measurements(runs):
    def line(name, values, limit):
        print(f"| {name} | " + " | ".join(values) + f" | {limit:.7g} |")

    for place in ("stage", "endpoint"):
        for kind in ("raw", "corrected"):
            found = [run["raw_stage_budget_max"] if (kind, place) == ("raw", "stage")
                     else run["corrected_stage_budget_max"] if place == "stage"
                     else run["endpoint"][f"{kind}_budget"] for run in runs]
            line(f"Maximum {kind} {place} budget", [f"{max(map(abs, one)):.7g}" for one in found], 1e-10)
    line("Limited-face divergence", [f"{run['endpoint']['divergence']['face_limited']:.7g}" for run in runs], 0.1)
    tables = [{**run["accuracy"]["fields"], "spectrum": run["accuracy"]["spectrum"]} for run in runs]
    for name in [*sorted(runs[0]["accuracy"]["fields"]), "spectrum"]:
        values = [table[name] for table in tables]
        line(name, [f"{v['error']:.7g} ({'pass' if v['error'] <= v['limit'] else 'fail'})" for v in values], values[0]["limit"])


if __name__ == "__main__":
    if sys.argv[1] == "brio":
        brio()
    else:
        {"vortex": vortex, "checks": checks, "measurements": measurements}[sys.argv[1]](
            [load(f"accelerated-vortex/{motion}") for motion in ("fixed", "rigid-rest")]
        )
