"""Print the two result tables of HLLD.md from the committed comparison.

usage: hlld_tables.py core | cubes
"""

import json
import sys

with open("evidence/20261211-hlld/comparison.json", encoding="utf-8") as file:
    cases = json.load(file)["cases"]
order = [cases[name] for name in ("baseline_gravity", "baseline_control", "hlld_gravity", "hlld_control")]
if sys.argv[1] == "core":
    # The outputs give volumes in 10⁻³ pc³ and masses in 1000 solar masses.
    for title, key, scale, digits in (
        ("Mass-weighted core density (code units)", "mean_core_density", 1, 6),
        ("Mean core cell volume (10⁻⁴ pc³)", "mean_core_cell_volume", 10, 5),
        ("Mass in core cohort (solar masses)", "core_mass", 1000, 2),
    ):
        values = [order[0]["samples"][0][key], *(case["samples"][-1][key] for case in order)]
        print(f"| {title} | " + " | ".join(f"{scale * value:.{digits}f}" for value in values) + " |")
else:
    for k, width in enumerate((0.25, 0.5, 0.75, 1.0)):
        changes = [100 * case["fixed_cube_density_fractional_change"][k] for case in order]
        print(f"| {width:.2f} | " + " | ".join(f"{change:.2f}%".replace("-", "−") for change in changes) + " |")
