"""Print result tables of RESULTS.md and SCALE_RESULTS.md from the committed evidence.

usage: tables.py fields | refinement | timings | endpoint | diagnostics | clock | reference
"""

import json
import statistics
import sys

FIELDS = ("density", "pressure", "velocity", "magnetic")


def load(name):
    with open(f"evidence/{name}.json", encoding="utf-8") as file:
        return json.load(file)


def row(*cells):
    print("| " + " | ".join(str(cell) for cell in cells) + " |")


def verdict(passed):
    return "pass" if passed else "fail"


def fields(found):
    waves = [run for name, runs in found.items() if name.startswith("wave") for key, run in runs.items() if key != "ladder"]
    row("Oblique waves, all", *(f"{max(run['norms'][field] for run in waves):.4g}" for field in FIELDS), waves[0]["tolerance"])
    for name, runs in sorted(found.items()):
        if name.startswith("mixed-"):
            run = runs.get("local", runs)
            row(name.removeprefix("mixed-"), *(f"{run['norms'][field]:.4g}" for field in FIELDS), run["tolerance"])


def refinement(found):
    for name, runs in sorted(found.items()):
        if name.startswith("wave-"):
            ladder = runs["ladder"]
            keys = ("coarse", "fine", "median_macro_initial", "median_macro_quarter")
            row(name.removeprefix("wave-"), *(f"{ladder[key]:.4g}" for key in keys), verdict(ladder["passed"]))


def timings():
    results = load("mac-timings-08a8b196")["results"]
    for case, name in (("periodic-blast-v1-16", "16³ blast"), ("periodic-orszag-tang-v1-32", "32³ vortex")):
        for workers in (1, 4, 8, 16):
            run = results[f"{case}-{workers}"]
            wall = run["median_wall_seconds"]
            row(name, workers, *(f"{wall[kind]:.4g}" for kind in ("local", "global-backoff")),
                *(f"{run[key]["global-backoff"]:.4g}×" for key in ("wall_speedup", "steady_speedup")))


def endpoint(runs):
    for name, one in runs[0]["endpoint"].items():
        both = [run["endpoint"][name] for run in runs]
        row(name, *(f"{found['value']:.6g}" for found in both), f"{one['limit']:.6g}",
            verdict(all(found["value"] <= found["limit"] for found in both)))


def diagnostics(runs):
    ends = [run["endpoint_diagnostics"] for run in runs]
    for name, key, limit in (
        ("Minimum stage density", "min_density", ">0"),
        ("Minimum stage pressure", "min_pressure", ">0"),
        ("Maximum corrected gas-budget residual", "budget", "1e-10"),
        ("Maximum deferred entropy-budget residual", "entropy_budget", "1e-10"),
        ("Maximum raw energy residual, including injection", "raw_energy_budget", "1e-10"),
        ("Accepted closure energy injection", "injection", "record"),
        ("Maximum reported projection residual", "projection_residual", "1e-9"),
    ):
        row(name, *(f"{run['local'][key]:.6g}" for run in runs), limit)
    for name, kind in (("Local", "local"), ("Global", "global")):
        row(f"{name} terminal limited-face divergence RMS",
            *(f"{end[kind]['dimensionless_divergence_rms']:.6g}" for end in ends), "0.1")
    row("Local terminal normalized guide-field mean error",
        *(f"{end['local']['normalized_mean_error']:.6g}" for end in ends), "1e-9")
    row("Local terminal unit-volume error", *(f"{abs(end['local']['volume'] - 1):.6g}" for end in ends), "1e-12")


def clock(runs):
    for run in runs:
        done, clocks = run["execution"], run["clock"]
        wall = round(done["wall_seconds"])
        row(run["motion"], done["job"], f"{wall // 3600}:{wall // 60 % 60:02}:{wall % 60:02}", f"{done['solver_seconds']:.2f}",
            *(clocks[key] for key in ("syncs", "mixed_syncs", "mixed_posts_in_synchronized_intervals", "rejected_trials")))


def reference(runs):
    for name, one in runs[0]["ct"]["local"].items():
        found = [run["ct"][kind][name] for run in runs for kind in ("local", "global_")]
        row(name, *(f"{f['value']:.6g} ({verdict(f['value'] <= f['limit'])})" for f in found), f"{one['limit']:.6g}")


if __name__ == "__main__":
    name = sys.argv[1]
    if name == "timings":
        timings()
    elif name in ("fields", "refinement"):
        {"fields": fields, "refinement": refinement}[name](load("reana-short-08a8b196")["comparisons"])
    else:
        {"endpoint": endpoint, "diagnostics": diagnostics, "clock": clock, "reference": reference}[name](
            [load(f"newton-scale-9770fd00-{motion}") for motion in ("fixed", "rigid-rest")]
        )
