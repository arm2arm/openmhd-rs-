"""Replay the three measured tables from a committed reduction, without NumPy."""
import json
from pathlib import Path
import sys


def print_table(path, table):
    cases = json.loads(path.read_text())["cases"]
    for case in ("kinetic", "thermal"):
        item = cases[case]
        run = item["runs"]["main"]
        if table == "energy":
            fields = [item["input"]["stellar_lsun"], run["direct_escape_lsun"],
                      run["scattered_escape_lsun"], run["thermal_escape_lsun"],
                      run["thermal_reabsorbed_lsun"]]
            print(f"| {case} | " + " | ".join(f"{n/1e9:.3f}" for n in fields)
                  + f' | {100*run["escape_fractions"][2]:.2f}% |')
        elif table == "camera":
            for view in ("face", "edge"):
                a = run["views"][view]
                fractions = [a["legacy_direct_fraction"][0], a["direct_fraction"][0],
                             a["scattered_fraction"][0], *a["total_fraction"]]
                print(f"| {case} | {view} | " + " | ".join(f"{n*100:.2f}%" for n in fractions) + " |")
        elif table == "noise":
            for view in ("face", "edge"):
                a = run["views"][view]
                compare = item["convergence"]["views"][view]
                fields = [*a["scattered_fraction_se"],
                          max(map(abs, compare["scattered_fraction_pilot_minus_main"]))]
                print(f"| {case} | {view} | " + " | ".join(f"{n*100:.3f}" for n in fields) + " |")
        else:
            raise ValueError("specify energy, camera or noise")


if __name__ == "__main__":
    print_table(Path(sys.argv[1]), sys.argv[2])
