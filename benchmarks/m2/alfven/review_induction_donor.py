"""Compare two potential donors at the same measured coupled initial state."""

import argparse
import gzip
import json
import math
from pathlib import Path

from diagnose_harmonic import dot, transverse
from evolution_inputs import COMPACT_RESIDUAL_CORRECTION, require, sha
from oblique_wave import GUIDE
from review_evolution import RawLines, header
from review_induction_rates import TERMS, measure_rates, rate_fit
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


def compare_streams(base, comparison, case, prior, *,
                    tags=(b"m2c-oblique-induction-rates-v1", b"m2c-oblique-induction-donor-v1")):
    count = prior["initial_cells_reproduced"]
    selector = [case["wave"].capitalize().encode(), str(count).encode(), str(case["threads"]).encode()]
    require(base.line().split() == [tags[0], *selector]
            and comparison.line().split() == [tags[1], *selector],
            "same measured wave, threads and owners")
    solve = base.line().split()
    require(comparison.line().split() == solve and len(solve) == 5 and solve[0] == b"SCALES",
            "reproduced baseline screened solve")
    if "quadratic_face_fallbacks" in prior:
        coverage = [b"FACE_RECONSTRUCTION", str(prior["quadratic_face_fallbacks"]).encode()]
        require(base.line().split() == comparison.line().split() == coverage,
                "reproduced baseline reconstruction coverage")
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


def measure_compact_residual(packet):
    pins = json.loads((packet / "origins.json").read_bytes())

    def verified(name):
        body = (packet / name).read_bytes()
        require(sha(body) == pins["records"][name], "acquired " + name)
        return json.loads(body)

    original, prior = [verified(name) for name in ("original-result.json", "original-review.json")]
    base, donor = [verified(name) for name in ("baseline-result.json", "donor-result.json")]
    case = base["case"]
    comparison = donor["case"]
    require(len({pins[key] for key in ("original", "original_reviewer", "baseline", "candidate")}) == 4
            and prior["passed"] is True and all(prior["checks"].values())
            and original["case"] == prior["case"]
            and all(row["returncode"] == 0 and not row["timed_out"] for row in (original, base, donor)),
            "separate original review and successful diagnostic workflows")
    if prior["schema"] == "m2c-segmented-full-period-wave-v1":
        segment = prior["assembled"]["segments"][0]
        require(prior["segments"][0]["workflow"] == pins["original"] and segment["first"] == 0
                and segment["stdout_sha256"] == original["stdout_sha256"]
                and prior["segments"][0]["result"]["sha256"] == pins["records"]["original-result.json"],
                "first original segment of the reviewed period")
    else:
        require(prior["schema"] == "m2c-full-period-wave-v1" and prior["workflow"] == pins["original"]
                and prior["raw_sha256"] == original["stdout_sha256"]
                and prior["native_result_sha256"] == pins["records"]["original-result.json"],
                "original reviewed full period")
    require(case["source"] == pins["source"] and case["original"] == pins["original"]
            and (case["n"], case["mesh"], case["wave"], case["face_reconstruction"])
            == (16, "jitter", "standing", COMPACT_RESIDUAL_CORRECTION)
            and case["motion"] in ("fixed", "rigid")
            and all(case[k] == prior["case"][k] for k in ("wave", "motion", "mesh", "n", "catalog_sha256"))
            and all(case[k] == comparison[k] for k in case if k not in ("args", "probe"))
            and case["args"] == ["induction-" + COMPACT_RESIDUAL_CORRECTION, "standing",
                                 "catalog.txt", str(case["threads"])]
            and comparison["args"] == ["induction-compact-residual-donor-v1", "standing",
                                       "catalog.txt", str(case["threads"])],
            "same exact compact residual inputs and distinct diagnostic commands")
    tags = (b"m2c-oblique-induction-" + COMPACT_RESIDUAL_CORRECTION.encode(),
            b"m2c-oblique-induction-compact-residual-donor-v1")
    with gzip.open(packet / "original.gz", "rb") as old_data, gzip.open(packet / "baseline.gz", "rb") as base_data:
        measured, rates = RawLines(old_data), RawLines(base_data)
        header(measured.line(), prior["case"], 1)
        original_rates = measure_rates(rates, measured, case, prior, 1)
        rates.finish(base)
        while measured.line():
            pass
        measured.finish(original)
    with gzip.open(packet / "baseline.gz", "rb") as base_data, gzip.open(packet / "donor.gz", "rb") as donor_data:
        base_raw, donor_raw = RawLines(base_data), RawLines(donor_data)
        result = compare_streams(base_raw, donor_raw, case, original_rates, tags=tags)
        base_raw.finish(base)
        donor_raw.finish(donor)
    return dict(schema="m2c-c02-compact-residual-donor-review-v1", case=case, origins=pins,
                baseline_solver=original_rates["solver"],
                quadratic_face_fallbacks=original_rates["quadratic_face_fallbacks"], **result)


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
    parser.add_argument("--compact-residual", action="store_true")
    args = parser.parse_args()
    if args.control:
        result = control()
    elif args.compact_residual:
        result = measure_compact_residual(args.packet)
    else:
        result = measure(args.packet)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
