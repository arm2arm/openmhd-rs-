"""Print result tables of RESULTS.md, SCALE_RESULTS.md, RERUNS.md and ISSUE_104_NEWTON.md from the committed evidence.

usage: tables.py fields | refinement | timings | endpoint | diagnostics | clock | reference
       tables.py rerun-fields | rerun-waves | rerun-timings | newton | newton-pilot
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


def rerun_fields():
    again, halved = (load(f"reana-{name}-9770fd00")["comparisons"] for name in ("short", "halving"))
    for title, found in (("Frozen waves", again), ("Step-halving waves", halved)):
        runs = [run for name, one in found.items() if name.startswith(("wave", "halving")) for key, run in one.items() if key != "ladder"]
        largest = [max(run["norms"][field] for run in runs) for field in FIELDS]
        limit = runs[0]["tolerance"]
        row(title, *(f"{value:.4g}" for value in largest), limit, verdict(max(largest) <= limit))
    for name, one in sorted(again.items()):
        if name.startswith(("mixed-", "single-")):
            run = one.get("local", one)
            found = [run["norms"][field] for field in FIELDS]
            row(name, *(f"{value:.4g}" for value in found), f"{run['tolerance']:g}", verdict(max(found) <= run["tolerance"]))


def rerun_waves():
    old, again, halved = (load(name)["comparisons"] for name in ("reana-short-08a8b196", "reana-short-9770fd00", "reana-halving-9770fd00"))
    for name in sorted(key.removeprefix("wave-") for key in again if key.startswith("wave-")):
        steps = halved[f"halving-{name}"]
        clock = all(steps[level]["checks"]["clock"] for level in "012")
        first, last = (steps[level]["norms"]["magnetic"] for level in "02")
        row(name, *(verdict(found[f"wave-{name}"]["ladder"]["passed"]) for found in (old, again)), verdict(clock),
            f"{first:.4g} → {last:.4g}", verdict(steps["ladder"]["passed"]))


def rerun_timings():
    results = load("mac-timings-9770fd00")["results"]
    for case, name in (("periodic-blast-v1-16", "16³ blast"), ("periodic-orszag-tang-v1-32", "32³ vortex")):
        for workers in (1, 4, 8, 16):
            run = results[f"{case}-{workers}"]
            wall = run["median_wall_seconds"]
            row(name, workers, *(f"{wall[kind]:.4g}" for kind in ("local", "global-backoff")),
                f"{run['wall_speedup']['global-backoff']:.4g}", run["trials"]["local"][0]["mixed_face_intervals"])


def newton():
    found = load("issue-104-newton")
    job = lambda name, kind: found["records"][f"wave-{name}-{kind}"]["job"]
    number = lambda value: f"{value:.4e}".replace("e-0", "e-")
    for name in ("standing-8-fixed", "standing-8-rigid", "standing-16-fixed", "standing-16-rigid", "travelling-8-fixed",
                 "travelling-8-rigid", "travelling-16-fixed", "travelling-16-rigid"):
        one = found["families"][name]
        field = [one["norms"][level]["magnetic"] for level in "012"]
        row(name, " / ".join(job(name, kind) for kind in ("0", "1", "2", "global")), *map(number, field),
            f"{field[0] / field[2]:.3f}", verdict(one["passed"]))


def newton_pilot():
    found = load("issue-104-newton")
    name = "travelling-8-rigid"
    for kind, title in (("0", "Local H"), ("1", "Local H/2"), ("2", "Local H/4"), ("global", "Heun H/32")):
        run = found["records"][f"wave-{name}-{kind}"]
        clock = run["clock"]
        error = "reference" if kind == "global" else f"{found['families'][name]['norms'][kind]['magnetic']:.4e}".replace("e-0", "e-")
        row(run["job"], title, f"{clock['observed_intervals']:,}", f"{clock.get('observed_events', clock['observed_intervals']):,}",
            clock["rejected_trials"], error)


AGAIN = {"rerun-fields": rerun_fields, "rerun-waves": rerun_waves, "rerun-timings": rerun_timings, "newton": newton,
         "newton-pilot": newton_pilot}

if __name__ == "__main__":
    name = sys.argv[1]
    if name in AGAIN:
        AGAIN[name]()
    elif name == "timings":
        timings()
    elif name in ("fields", "refinement"):
        {"fields": fields, "refinement": refinement}[name](load("reana-short-08a8b196")["comparisons"])
    else:
        {"endpoint": endpoint, "diagnostics": diagnostics, "clock": clock, "reference": reference}[name](
            [load(f"newton-scale-9770fd00-{motion}") for motion in ("fixed", "rigid-rest")]
        )
