"""Audit the registered width change against all six archived four-width traces."""

import argparse
import json
from pathlib import Path

from evolution_inputs import sha
from review_initial import require
from review_split_boost_step import COMPACT, PROJECTED
from split_projection import WAVES, reduce_cases, replay
from split_symbol import RADII
from verify_split_symbol import LIMIT, SUMMARY, opening_errors


ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "tests/reference/m2c_oblique_wave/split-projection-20261215/summary.json"
PROTOCOL = "m2c-compact-split-projection-first-step-v1"
MODES = {"projected": PROJECTED, "compact": COMPACT}
WIDTHS = {"projected": RADII[0], "compact": RADII[1]}
EXPECTED = {"projected": 0.6880787380570694, "compact": 0.12929178843953332}


def reference():
    raw = ARCHIVE.read_bytes()
    require(sha(raw) == SUMMARY, "registered projected archive")
    return json.loads(raw)["pairs"]


def check_baseline(current, archived):
    for key in ("native_bytes", "raw_sha256"):
        require(current[key] == archived[key], "byte-identical four-width trace")


def check_opening(rows, arm, error):
    require(abs(error - EXPECTED[arm]) <= LIMIT, "registered Fourier L1")
    return opening_errors((line.encode("ascii") for line in rows), "projected", WIDTHS[arm])


def join(cases):
    archived = reference()
    result = reduce_cases(cases, modes=MODES, opening_l1=EXPECTED["projected"], protocol=PROTOCOL)
    result.update(baseline_sha256=SUMMARY, widths={a: float(r) for a, r in WIDTHS.items()},
                  predicted_L1=EXPECTED, divergence_increases=[])
    for wave in WAVES:
        for index in range(3):
            key = f"{wave}-{index}"
            pair = result["pairs"][key]
            check_baseline(pair["projected"], archived[key]["projected"])
            for arm in MODES:
                cells = cases[arm, wave, index]["boost_endpoints"][0]
                opening = pair[arm]["initial"]
                opening["symbol_max_abs"] = check_opening(cells, arm, opening["B_L1_over_amplitude"])
            for endpoint in ("initial", "final"):
                delta = pair[endpoint + "_change"]["divergence_rms"]
                for operator, value in delta.items():
                    if value > 0:
                        result["divergence_increases"].append([key, endpoint, operator])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("case", "join"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.action == "case":
        result = replay(args.directory, args.workers, modes=MODES)
    else:
        result = join({
            (arm, wave, i): json.loads((args.directory / f"{arm}-{wave}-{i}.json").read_bytes())
            for arm in MODES for wave in WAVES for i in range(3)})
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
