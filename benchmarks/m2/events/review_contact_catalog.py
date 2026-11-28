"""Reduce the original 69-site face-contact measurements, including a failed calibration."""

import argparse
import ast
import json
import math
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path

from review_plane_catalog import load_archive, need, sha, verified_cases

PILOT = "p-28-1-012"


def submission_history(directory, idx, ref):
    """Bind each replacement to a failed scheduler attempt and the same inputs."""
    history = ref["submission_history"]
    original = history["original_catalog"]
    good, errors = original["good"], original["errors"]
    recovered = history["scheduler_recoveries"]
    paths = ref["paths"]
    need(
        history["schema"] == "m2c-contact-comparison-submissions-v1"
        and set(errors) == set(recovered)
        and not set(good).intersection(errors)
        and set(good) | set(errors) == set(paths)
        and all(paths[k] == row for k, row in good.items()),
        "all first-attempt comparisons retained",
    )
    archive = load_archive(
        directory / "reference.tar.gz", ref["sha256"], ref["members"]
    )
    used = {idx["parent"], *idx["test_ids"].values(), *idx["paths"].values()}
    used.update(row["uuid"] for row in paths.values())
    failed_ids = {}
    for key, case in recovered.items():
        old = case["terminal"]
        status, logs, release = case["status"], case["logs"], case["release"]
        failed = old["id"]
        base = (
            "openmhd-kcontact-ref-"
            + idx["source"][:7]
            + "-"
            + ref["revision"][:7]
            + "-"
            + key
        )
        selected = json.loads(archive[key + "/terminal.json"])
        actual_inputs = json.loads(archive[key + "/inputs.json"])
        need(
            old == ast.literal_eval(errors[key]) == release["original"]
            and failed not in used
            and old["name"] == base
            and old["workflow"] == base + ".1"
            and old["status"] == "failed"
            and old["version"] == 1
            and status["id"] == logs["workflow_id"] == failed
            and status["status"] == "failed"
            and status["name"] == logs["workflow_name"] == old["workflow"],
            key + " original failed workflow",
        )
        log = json.loads(logs["logs"])
        need(
            not log["job_logs"]
            and "Job submission failed because of DB connection issues"
            in log["workflow_logs"]
            and 'could not translate host name "reana-db.reana"' in log["workflow_logs"]
            and all(
                status["progress"][stage] == {"job_ids": [], "total": 0}
                for stage in ("running", "finished", "failed")
            ),
            key + " scheduler failure before job execution",
        )
        original_inputs = case["inputs"]
        for label, data in (
            ("inputs", original_inputs),
            ("status", status),
            ("logs", logs),
        ):
            raw = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
            need(
                sha(raw) == release["original_" + label + "_sha256"],
                key + " original " + label,
            )
        need(
            release["schema"] == "m2c-independent-comparison-database-recovery-v1"
            and release["key"] == key
            and release["native"] == idx["paths"][key] == paths[key]["native"]
            and release["new_name_prior_matches"] == []
            and release["new_name"] == selected["name"] == base + "-db1"
            and selected["workflow"] == selected["name"] + ".1"
            and selected["status"] == "finished"
            and selected["id"] == paths[key]["uuid"] == actual_inputs["uuid"]
            and original_inputs["uuid"] == failed
            and original_inputs["files"]
            == release["original_verified_files"]
            == actual_inputs["files"]
            and case["intent"]
            == {
                "name": base,
                "inputs": {k: v["sha256"] for k, v in actual_inputs["files"].items()},
            }
            and release["unchanged_spec"] == sha(archive[key + "/reana.yaml"]),
            key + " same uploaded inputs and selected comparison",
        )
        used.add(failed)
        failed_ids[key] = {"failed": failed, "selected": selected["id"]}
    return failed_ids


def arguments(p):
    words = [
        "periodic" if p["periodic"] else "bounded",
        p["dt"],
        *p["anchor"],
        *p["width"],
        str(len(p["sites"])),
    ]
    for site in p["sites"]:
        words.extend(
            [
                site["id"],
                *site["position"],
                *site["velocity"],
                *map(str, site["winding"]),
            ]
        )
    return words


def verify(native, originals):
    idx, ref, measured, workflows = verified_cases(
        native,
        originals,
        schema="m2c-kinetic-contact-packet-v1",
        integration="kinetic_contact3",
        executable="kinetic-contact3",
        arguments=arguments,
        memory="4Gi",
        pilot=PILOT,
    )
    n = len(measured)
    recovered = submission_history(native, idx, ref)
    pilot = idx["calibration"]["passed"]
    groups = defaultdict(dict)
    maxima = {"corner": 0.0, "normal": 0.0, "area_relative": 0.0}
    failures = {}
    contributions = Counter()
    for key, (p, r) in sorted(measured.items()):
        coordinate = (p["periodic"], p["epsilon_exponent"], p["centre_shift_1024"])
        perm = tuple(p["permutation"])
        need(
            (r["periodic"], r["depth"], r["shift"]) == coordinate
            and tuple(r["axes"]) == perm
            and r["schema"] == "m2c-dyadic-face-comparison-v1"
            and perm not in groups[coordinate],
            key + " path identity",
        )
        stages = r["stages"]
        need(len(stages) == 7, key + " seven knots")
        times = tuple(s["tag"] for s in stages)
        need(
            times[0] == 0
            and times[-1] == 1 << 20
            and len(set(times)) == 7
            and times == tuple(sorted(times)),
            key + " ordered physical clock",
        )
        for i, s in enumerate(stages):
            need(s["positive"] is (2 <= i <= 4), key + " expected exact face presence")
            if s["failures"]:
                failures.setdefault(key, []).append(
                    {"tag": s["tag"], "errors": s["failures"]}
                )
                contributions.update(s["failures"])
        need(
            r["passed"] is (key not in failures)
            and r["passed"] is ref["paths"][key]["passed"],
            key + " consistent verdict",
        )
        groups[coordinate][perm] = times
        errors = r["maximum_backend_errors"]
        need(set(errors) == set(maxima), key + " metric names")
        for name, val in errors.items():
            need(math.isfinite(val) and val >= 0, key + " finite metric")
            maxima[name] = max(maxima[name], val)
    mismatches = []
    if pilot:
        need(
            n == 108
            and set(groups) == set(product([False, True], [9, 16, 28], [-1, 0, 1])),
            "full released family",
        )
        for key, rows in sorted(groups.items()):
            need(set(rows) == set(permutations(range(3))), "six permutations")
            if len(set(rows.values())) != 1:
                mismatches.append(list(key))
    else:
        need(
            set(measured) == {PILOT} and PILOT in failures,
            "calibration failure retained at its original scope",
        )
    return {
        "schema": "m2c-dyadic-face-catalog-v1",
        "source": idx["source"],
        "reference": ref["revision"],
        "passed": pilot and n == 108 and not failures and not mismatches,
        "calibration": idx["calibration"],
        "paths_acquired": n,
        "registered_paths": 108,
        "controls": len(idx["controls"]),
        "selected_workflows": workflows,
        "attempted_workflows": workflows + len(recovered),
        "scheduler_recoveries": recovered,
        "path_stage_pairs": 7 * n,
        "positive_path_stage_pairs": 3 * n,
        "empty_path_stage_pairs": 4 * n,
        "maximum_reported_backend_errors": maxima,
        "permutation_mismatches": mismatches,
        "failed_stages": failures,
        "failure_counts": dict(contributions),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["native", "originals", "summary"]:
        p.add_argument(name, type=Path)
    a = p.parse_args()
    a.summary.write_text(
        json.dumps(
            verify(a.native, a.originals), indent=2, sort_keys=True, allow_nan=False
        )
        + "\n"
    )
