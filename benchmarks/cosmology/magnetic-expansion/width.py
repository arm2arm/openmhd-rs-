"""Recompute the original and fixed-width diagnostics from one corrected build."""
import argparse
import hashlib
import json
from pathlib import Path

from check import CASES, check, records, relative_difference, require


def review(directory):
    runs = json.loads((directory / "provenance.json").read_bytes())["runs"]
    cases = dict(CASES, alfven_32_wide=(32, 64, 0.01), alfven_32_wide_half_step=(32, 128, 0.01))
    require(runs.keys() == cases.keys() and len({r["inputs"]["solver"] for r in runs.values()}) == 1,
            "incomplete or inconsistent executable inventory")
    reports, samples = {}, {}
    for case, spec in cases.items():
        path = directory / (case + ".txt")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == runs[case]["archived_sha256"],
                f"changed log for {case}")
        reports[case], samples[case] = check(directory, case, spec=spec, side=8 if "wide" in case else 4)
    leak = [row for _, row in records(directory / "homogeneous_expansion.txt",
                                     "homogeneous_expansion", ("TRANSVERSE ",))]
    require([i for i, _ in leak] == list(range(1, 17)) and all(0 <= v < 1e-10 for _, v in leak),
            "homogeneous transverse comoving field")
    joint = {k: v["joint"] for k, v in reports.items() if "joint" in v}

    def changes(case):
        nominal, exact = samples[case]
        half, _ = samples[case + "_half_step"]
        return list(map(relative_difference, nominal, half, exact))

    original = [joint["alfven_8"] >= 2 * joint["alfven_16"],
                joint["alfven_16"] >= 2 * joint["alfven_32"]]
    widths = [joint["alfven_16" + suffix] >= 2 * joint["alfven_32_wide" + suffix]
              for suffix in ("", "_half_step")]
    temporal = {name: changes(name) for name in ("alfven_16", "alfven_32_wide")}
    return dict(cases=reports, homogeneous_peak=max(v for _, v in leak), original_ladder=original,
                fixed_width_pairs=widths, clock_changes=temporal,
                individual_pass=all(v.get("wave_pass", True) for v in reports.values()),
                clocks_pass=all(max(values) < 1e-3 for values in temporal.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    result = review(parser.parse_args().directory)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not (all(result["original_ladder"]) and all(result["fixed_width_pairs"])
                              and result["individual_pass"] and result["clocks_pass"])))
