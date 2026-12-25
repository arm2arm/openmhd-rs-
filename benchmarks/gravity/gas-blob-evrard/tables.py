"""Print the timing tables of this folder from the committed records.

usage: tables.py threads | events
"""

import json
import sys


def load(name):
    with open(f"evidence/20261211/{name}.json", encoding="utf-8") as file:
        return json.load(file)


if sys.argv[1] == "threads":
    for run in ("pilot-serial", "pilot-team2", "pilot-team16"):
        timing = load(f"{run}/timing")
        reached = next(m for m in timing["accepted_macros"] if abs(m["to_time"] - 0.05) < 1e-12)
        print(
            f"| [{timing['actual_team_threads']}](evidence/20261211/{run}/timing.json) | {reached['elapsed_total']:.3f} s "
            f"| {timing['median_smooth_macro_seconds']:.3f} s | {timing['accepted_archive_time']:.3f} "
            f"| {timing['run_elapsed_seconds']:.3f} s |"
        )
else:
    verdict = load("event-profile-verdict")
    phases = [verdict[f"{kind}_phase_seconds"] for kind in ("baseline", "indexed")]
    for title, values in (
        ("Event planning", [verdict[f"{kind}_planning_seconds"] for kind in ("baseline", "indexed")]),
        (f"Endpoint tessellation over {phases[0]['steps']} microsteps", [p["tessellation"] for p in phases]),
        ("Endpoint operator construction", [p["operators"] for p in phases]),
        ("Physical Heun update and ledger", [p["heun_and_ledger"] for p in phases]),
        ("Whole event macro", [verdict[f"{kind}_macro_seconds"] for kind in ("baseline", "indexed")]),
        ("Whole replay to t=0.075", [verdict[f"{kind}_elapsed_seconds"] for kind in ("baseline", "indexed")]),
    ):
        print(f"| {title} | " + " | ".join(f"{value:.3f} s" for value in values) + " |")
