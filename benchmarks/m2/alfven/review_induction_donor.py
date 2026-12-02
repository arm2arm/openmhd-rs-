"""Compare two potential donors at the same measured coupled initial state."""

import argparse
import gzip
import json
import math
from pathlib import Path

from diagnose_harmonic import dot, transverse
from evolution_inputs import require, sha
from oblique_wave import GUIDE
from review_evolution import RawLines
from review_induction_rates import TERMS, rate_fit
from review_initial import number


ADDITIONAL = ("guide_cleaning", "electromotive", "distortion", "standard_transport",
              "low_dissipation_transport", "low_dissipation_raw", "low_dissipation_correction",
              "finite_volume")


def summed(terms):
    return tuple(map(math.fsum, zip(*terms)))


def check_sum(expected, terms):
    error = 0.
    for wanted, contributions in zip(expected, zip(*terms)):
        discrepancy = abs(wanted - math.fsum(contributions))
        scale = max(1., abs(wanted), math.fsum(map(abs, contributions)))
        require(discrepancy <= 256 * math.ulp(1.) * scale, "potential terms or unchanged target disagree")
        error = max(error, discrepancy)
    return error


def compare_streams(base, comparison, case, prior):
    count = prior["initial_cells_reproduced"]
    selector = [case["wave"].capitalize().encode(), str(count).encode(), str(case["threads"]).encode()]
    require(base.line().split() == [b"m2c-oblique-induction-rates-v1", *selector]
            and comparison.line().split() == [b"m2c-oblique-induction-donor-v1", *selector],
            "same measured wave, threads and owners")
    solve = base.line().split()
    require(comparison.line().split() == solve and len(solve) == 5 and solve[0] == b"SCALES",
            "reproduced baseline screened solve")
    candidate = comparison.line().split()
    require(len(candidate) == 4 and candidate[0] == b"LOW_DISSIPATION_SOLVE", "alternate solve record")
    iterations = int(candidate[1])
    rhs, residual = map(number, candidate[2:])
    require(iterations >= 0 and rhs >= 0. and 0 <= residual <= 1e-9, "verified alternate screening residual")

    details = {name: [] for name in (*TERMS, *ADDITIONAL, "total", "low_dissipation_total")}
    errors = dict(baseline_raw=0., low_dissipation_raw=0., physical_target=0.)
    previous = b""
    for _ in range(count):
        baseline = base.line().split()
        newer = comparison.line().split()
        require(len(baseline) == 24 and baseline[0] == b"RATE_CELL" and baseline[1] > previous
                and len(newer) == 48 and newer[0] == b"DONOR_CELL" and newer[1:24] == baseline[1:],
                "reproduced baseline owner, state, rates and target words")
        previous = baseline[1]
        volume = number(baseline[2])
        initial = list(map(number, baseline[6:9]))
        require(volume > 0., "positive original cell volume")
        harmonic = transverse([a - b for a, b in zip(initial, GUIDE)])
        words = list(map(number, newer[12:]))
        rates = dict(zip((*TERMS, *ADDITIONAL), (words[i:i+3] for i in range(0, len(words), 3))))
        common = [rates[name] for name in ("guide_cleaning", "electromotive", "distortion")]
        relations = {
            "baseline_raw": (rates["raw"], [*common, rates["standard_transport"]]),
            "low_dissipation_raw": (rates["low_dissipation_raw"], [*common, rates["low_dissipation_transport"]]),
            "physical_target": (rates["target"], [rates["finite_volume"]]),
        }
        for key, (rate, pieces) in relations.items():
            errors[key] = max(errors[key], check_sum(rate, pieces))
        rates["total"] = summed([rates[name] for name in ("geometry", "raw", "correction")])
        rates["low_dissipation_total"] = summed(
            [rates[name] for name in ("geometry", "low_dissipation_raw", "low_dissipation_correction")])
        for name, result in details.items():
            result.append((volume, transverse(rates[name]), harmonic, dot(rates[name], GUIDE)))
    measured = {term: rate_fit(rows) for term, rows in details.items()}
    require(all(measured[name] == prior["terms"][name] for name in (*TERMS, "total")),
            "exact reduction of all original baseline rates")
    return dict(terms=measured, max_recomposition_error=errors,
                low_dissipation_solve=dict(iterations=iterations, rhs_norm=rhs, residual=residual),
                analytic_phase_rate=prior["analytic_phase_rate"],
                initial_cells_reproduced=count)


def measure(packet):
    pins = json.loads((packet / "origins.json").read_bytes())

    def verified(name):
        raw = (packet / name).read_bytes()
        require(sha(raw) == pins["records"][name], "acquired " + name)
        return json.loads(raw)

    base, prior, candidate = [verified(name) for name in
                              ("baseline-result.json", "baseline-review.json", "donor-result.json")]
    case = candidate["case"]
    require(prior["schema"] == "m2c-c02-initial-induction-rate-review-v1"
            and prior["case"] == base["case"] and prior["origins"]["diagnostic"] == pins["baseline"]
            and prior["origins"]["records"]["diagnostic-result.json"] == pins["records"]["baseline-result.json"]
            and all(row["returncode"] == 0 and row["timed_out"] is False for row in (base, candidate)),
            "original measured and independently reviewed baseline")
    require(case["probe"] == "initial_donor" and case["source"] == pins["source"]
            and case["baseline"] == pins["baseline"] and case["original"] == prior["origins"]["original"]
            and case["args"] == ["induction-donor", case["wave"], "catalog.txt", str(case["threads"])]
            and all(case[k] == base["case"][k] for k in ("wave", "motion", "mesh", "threads", "n", "catalog_sha256"))
            and prior["initial_cells_reproduced"] == case["n"] ** 3 == 4096,
            "same original C02 catalog and measured state")
    with gzip.open(packet / "baseline.gz", "rb") as old_data, gzip.open(packet / "donor.gz", "rb") as new_data:
        original, stream = RawLines(old_data), RawLines(new_data)
        report = compare_streams(original, stream, case, prior)
        original.finish(base)
        stream.finish(candidate)
    return dict(schema="m2c-c02-induction-donor-review-v1", origins=pins, case=case, **report)


def control():
    common = [(1., 2., -3.), (0., -1., 2.)]
    original = summed([*common, (0.25, 0., 0.)])
    changed = summed([*common, (0.125, 0., 0.)])
    require(check_sum(original, [*common, (0.25, 0., 0.)]) == 0.
            and check_sum(changed, [*common, (0.125, 0., 0.)]) == 0., "same common raw terms")
    try:
        check_sum(changed, [*common, (0.25, 0., 0.)])
    except ValueError as error:
        require(str(error) == "potential terms or unchanged target disagree", "causal mismatched donor error")
    else:
        raise ValueError("unmatched transport passed")
    return dict(passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    result = control() if args.control else measure(args.packet)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
