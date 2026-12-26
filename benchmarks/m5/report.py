"""Regenerate the release tables from compact M1 reductions and the C03 archive."""

import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "tests/reference"
M1 = REF / "m1_final_acceptance"
DRIFT = REF / "m2_c03_recovery/bdeda42e1f"
sys.path.insert(0, str(ROOT / "benchmarks/m2/c03/recovery"))
from outcome import require, summarize  # noqa: E402


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def reference():
    def fresh(name):
        return read(M1 / f"evidence/fresh/{name}.json.gz")

    decision = read(M1 / "acceptance.json")
    total = read(M1 / "evidence/fresh/summary.json")
    verdict = fresh("registered_verdict")
    phases = verdict["phases"].values()
    checks = [v for phase in phases for v in phase["checks"].values()]
    require(decision["decision"] == "accepted" and decision["binary_sha256"] ==
            total["binary_sha256"] == verdict["binary_sha256"] and
            total["all_independent_checks_passed"] and verdict["all_registered_phase_checks_passed"]
            and all(checks) and len(checks) == 58 and total["verified_matrix_cases"] == 214,
            "M1 decision, binary or registered checks")
    waves = fresh("waves_independent")["spatial"]
    loops = [p for p in fresh("medium_independent")["pairs"] if p["case"] == "loop"]
    require(len(waves) == len(loops) == 8 and all(p["status"] == "pass" for p in waves)
            and all(p["passed"] for p in loops), "wave or loop evidence")
    print("| 2.5D reference | Measurement |")
    print("| --- | ---: |")
    print(f"| Cases / checks / boost pairs | {total['verified_matrix_cases']} / {len(checks)} / "
          f"{total['independently_reduced_boost_pairs']} |")
    print(f"| Alfvén, lowest fitted order of B | {min(p['finest_three_order'] for p in waves):.4f} |")
    worst = max(p["relative_L1"]["loop_amplitude"]["B"] for p in loops)
    print(f"| Field loop, largest boost difference in B / amplitude | {worst:.3e} |")
    for group, label, name, size in (("shock", "Brio–Wu", "brio-wu", 1024),
                                     ("vortex", "Orszag–Tang", "orszag-tang", 256)):
        data = fresh(group + "/independent_reference")["measured"]
        rho = data[f"{name}_n{size}_j0.0_base"]["reference_errors"]["rho"]
        print(f"| {label}, N = {size}, density L1 / L2 | {rho['L1']:.5g} / {rho['L2']:.5g} |")


def drift(folder):
    # Reconstitute the combined reduction from its 24 staging rows and four
    # endpoint reports. Let the original reviewer bind them to the frozen matrix.
    stage = read(folder / "diagnostics.json.gz")
    endpoints = {}
    for key in stage["pending"]:
        row = read(folder / (key + ".json.gz"))
        row.pop("regions", None)
        endpoints["rec-" + key] = row
    cases = {**stage["cases"], **endpoints}
    combined = dict(stage, cases=cases, pending=[], complete=len(cases) == 28,
                    passed=stage["staging_passed"] and all(r["passed"] for r in cases.values()))
    result = summarize(combined, folder)
    require(result == read(folder / "outcome.json"), "C03 decision differs")
    return endpoints, result


def cartesian():
    endpoints, result = drift(DRIFT)
    print()
    print("| Drift, 64³ | Density error | Max budget | Cell LS | Face mean | Limited face |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for key, row in sorted(endpoints.items()):
        end = row["physical"]["endpoint"]
        errors = row["measurement"]["reference_accuracy"]["fields"]["errors"]
        norms = end["dimensionless_divergence_rms"]
        print(f"| {key[4:]} | {errors['dens']:.4g} | {row['physical']['stages']['maximum_budget_error']:.3e} | "
              f"{norms['cell_ls']:.3e} | {norms['face_mean']:.3e} | {norms['face_limited']:.3e} |")
    print()
    print(f"Drift passed {sum(result['six'].values())}/{len(result['six'])} deciding checks "
          f"over {result['matrix_rows']} cases, including {result['boost_pairs']} boost comparisons.")


if __name__ == "__main__":
    reference()
    cartesian()
