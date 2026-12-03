"""Integrate the independently reviewed phase rates on the two recorded paths."""
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import sys
import tarfile


def pin(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def integral(times, rates):
    return math.fsum(
        (right - left) * (a + b) / 2
        for left, right, a, b in zip(times, times[1:], rates, rates[1:])
    )


def read_phase_archive(root):
    declaration = json.loads((root / "verification.json").read_bytes())["archive"]
    packed = (root / "evidence.tar.gz").read_bytes()
    if pin(packed) != {key: declaration[key] for key in ("bytes", "sha256")}:
        raise ValueError("phase archive identity")
    archive = {}
    with tarfile.open(fileobj=BytesIO(packed), mode="r:gz") as store:
        requested = (
            "summary.json",
            "compact-cell-averages-v1/review/outputs/review.json",
            "wide-center-compact-jump-v1/review/outputs/review.json",
        )
        for name in requested:
            member = store.getmember(name)
            if not member.isfile():
                raise ValueError("expected an archived regular file")
            body = store.extractfile(member).read()
            if pin(body) != declaration["members"][name]:
                raise ValueError("archived phase evidence identity")
            archive[name] = body
    return archive


def compare(root):
    archive = read_phase_archive(root)
    profiles = ("compact-cell-averages-v1", "wide-center-compact-jump-v1")
    body = archive["summary.json"]
    summary = json.loads(body)
    times = None
    steps = None
    compared = {}
    if set(summary["outcomes"]) != set(profiles):
        raise ValueError("the two selected full-period reviews are required")
    for profile in profiles:
        outcome = summary["outcomes"][profile]
        receipt = outcome["review"]
        data = archive[f"{profile}/review/outputs/review.json"]
        if pin(data) != receipt["outputs"]["review.json"]:
            raise ValueError("independent phase report identity")
        report = json.loads(data)
        selection = report["selection"]
        if (
            report != outcome["result"]
            or report["schema"] != "m2c-c02-fixed-wave-phase-samples-v1"
            or report["exact_ordinary_trace"] is not True
            or report["endpoints_match"] is not True
            or selection["profile"] != profile
            or selection["source"] != summary["source"]
        ):
            raise ValueError("the original evolution and independent endpoint pins")
        samples = report["samples"]
        grid = [row["time"] for row in samples]
        indices = [row["step"] for row in samples]
        if times is None:
            times, steps = grid, indices
        if (
            times != grid
            or steps != indices
            or len(grid) != 22
            or grid[0] != 0
            or not all(math.isfinite(a) and a < b for a, b in zip(grid, grid[1:]))
        ):
            raise ValueError("both periods require the same increasing sample grid")

        expected = math.tau / grid[-1]
        rate_errors = [row["phase_rate_error"] for row in samples]
        target_errors = [row["target_phase_rate_error"] for row in samples]
        terms = {
            label: integral(grid, [row["rates"][label]["phase"] for row in samples])
            for label in ("raw", "correction", "geometry")
        }
        total = integral(grid, rate_errors)
        target = integral(grid, target_errors)
        mismatch = integral(grid, [a - b for a, b in zip(rate_errors, target_errors)])
        if not (
            math.isclose(math.fsum(terms.values()) - math.tau, total, rel_tol=0, abs_tol=1e-12)
            and math.isclose(report["phase"]["trapezoidal_phase_change"], total, rel_tol=0, abs_tol=1e-12)
            and math.isclose(target + mismatch, total, rel_tol=0, abs_tol=1e-12)
            and all(
                math.isclose(row["rates"]["target"]["phase"] - expected, error, rel_tol=0, abs_tol=1e-12)
                for row, error in zip(samples, target_errors)
            )
        ):
            raise ValueError("phase budget does not reproduce the archived phase rates")
        measured = report["phase"]["cumulative_phase_change"]
        compared[profile] = {
            "realized_rate_error_integral": total,
            "finite_volume_target_rate_error_integral": target,
            "realized_minus_target_integral": mismatch,
            "measured_phase_change": measured,
            "measured_minus_sampled_integral": measured - total,
            "rate_terms_integrals": terms,
            "review": {"uuid": receipt["uuid"], **pin(data)},
            "evolution_uuid": selection["sampled"],
            "initial_rate_error": rate_errors[0],
            "first_negative_rate_time": report["phase"]["first_negative_rate_time"],
        }
    return {
        "schema": "openmhd-c02-phase-budget-v1",
        "units": "radians",
        "method": "composite trapezoid on the same recorded accepted states",
        "source": summary["source"],
        "phase_review_summary": pin(body),
        "sample_steps": steps,
        "sample_times": times,
        "profiles": compared,
        "whole_C02": False,
    }


if __name__ == "__main__":
    result = compare(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
