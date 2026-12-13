"""Summarize one combined REANA reduction against its archived staging and endpoint reports.

This is a provenance check. Run reduce.py against the native traces and CT
tables first. Newton diagnostics and extra pilot cases cannot supply a row.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from selection import check, RECORDS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def summarize(complete, archive):
    pins = {}

    def evidence(name):
        raw = (archive / name).read_bytes()
        pins[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)

    stage = evidence("diagnostics.json.gz")
    controls = evidence("prerequisites.json")
    selected = check(controls)
    flag, build = selected["flag"], selected["build"]
    timing, restarts = evidence("timing.json"), evidence("restarts.json")
    require(restarts["passed"] and len(restarts["cases"]) == 4 and len(timing["cases"]) == 4
            and all(record["build"] == build and record["flag"] == flag for record in (timing, restarts)),
            "one build for the timing and restart comparisons")
    require(complete["selected"] and complete["staging_passed"] and complete["complete"]
            and not complete["pending"] and stage["staging_passed"] and not stage["complete"]
            and complete["prerequisites"] == stage["prerequisites"] == controls
            and complete["build"] == stage["build"] == build, "complete selected release")
    matrix = json.loads((Path(__file__).resolve().parents[1] / "freeze_v1.json").read_bytes())["matrix"]
    expected = {row["id"] for row in matrix}
    pending = {row["id"] for row in matrix if row["role"] == "accuracy"}
    cases = complete["cases"]
    require(len(matrix) == len(expected) == len(cases) == len({row["uuid"] for row in cases.values()}) == 28
            and {row["case"]["matrix"] for row in cases.values()} == expected
            and set(stage["pending"]) == timing["cases"].keys() == pending, "distinct registered rows")
    require(len(stage["cases"]) == 24 and all(cases[k] == v and v["passed"] for k, v in stage["cases"].items()),
            "staging reports agree with the combined reduction")
    for group, count in (("ladders", 4), ("boosts", 8)):
        require(stage[group] == complete[group] and len(stage[group]) == count
                and all(v["passed"] for v in stage[group].values()), "matching " + group)

    endpoints = {}
    for key in sorted(pending):
        row = cases["rec-" + key]
        archived = evidence(key + ".json.gz")
        archived.pop("regions", None)  # supplemental shell decomposition
        require(archived == row and row["case"]["matrix"] == key and row["case"]["threads"] == 8,
                "same independently reviewed endpoint")
        result = dict(workflow=row["uuid"], passed=row["passed"])
        if "measurement" in row:
            physical, accuracy = row["physical"], row["measurement"]["reference_accuracy"]
            fields = accuracy["fields"]
            require(len(fields["checks"]) == 12 and row["passed"] == (
                physical["passed"] and row["divergence_passed"] and accuracy["passed"]),
                "endpoint and aggregate decisions agree")
            result.update(failed_fields=sorted(k for k, v in fields["checks"].items() if not v),
                          spectrum=accuracy["spectrum"], stages=physical["stages"],
                          divergence_rms=physical["endpoint"]["dimensionless_divergence_rms"],
                          checkpoints=len(row["segments"]), endpoint_sha256=row["segments"][-1]["checkpoint"])
            if "blast_inversion" in accuracy:
                result["inversion_passed"] = all(accuracy["blast_inversion"]["checks"].values())
        else:
            require(not row["passed"], "an incomplete trajectory cannot pass")
            result["last_recorded_corrector"] = row.get("last_recorded_corrector")
        endpoints[key] = result

    six = {key: comparison["passed"] for key, comparison in complete["ladders"].items()
           if key.startswith("sphere-")}
    six.update({key: value["passed"] for key, value in endpoints.items()})
    require(len(six) == 6 and all(six.values()) == complete["passed"], "one six-case verdict")
    return dict(schema="openmhd-c03-recovery-outcome-v1", selection=RECORDS[flag], build=build, flag=flag,
                evidence_sha256=pins, matrix_rows=len(cases), staging_passed=True,
                boost_pairs=len(complete["boosts"]), ladder_count=len(complete["ladders"]),
                six=six, endpoints=endpoints, passed=complete["passed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("combined", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(json.loads(args.combined.read_bytes()), args.archive), indent=2, allow_nan=False))
