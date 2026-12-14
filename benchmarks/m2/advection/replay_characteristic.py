"""Replay the scoped F02 characteristic qualification from the three local archives.

The 130 campaign cases have checksummed receipts. The 14 earlier cases also
have native output files. This command never starts a solver or a workflow.
"""
import hashlib
import io
import itertools
import json
import math
from pathlib import Path
import tarfile

REFERENCE = Path(__file__).resolve().parents[3] / "tests/reference"
FOLDER = REFERENCE / "m2c_compact_fields/20261202-low-dissipation"
F01 = REFERENCE / "m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json"
# The qualification pins the campaign report. These earlier reports independently
# bind the archive bytes and the original workflow records for the reused cases.
PINS = {
    "qualification": "441517379106698ef2bfb3039f277cca71be4f43d2536b71757e06447844525b",
    "pilot-results": "e98c8a08960e48ce3aed44add4f49200629e38a67cde2f94b4c8ec7c54409209",
    "fine-results": "97b74cef02172d6286b318edd01ee2c375424dd3085ed3c9c8cfd018c53d26a0",
}
RECOVERED = "f02-fixed-fresh-a-tube-z"
SIDES = (8, 16, 32)


def require(ok, label):
    if not ok:
        raise ValueError(f"F02 replay failed at {label}")


def pinned(data, record, label):
    require(len(data) == record["bytes"] and hashlib.sha256(data).hexdigest() == record["sha256"],
            label)
    return data


def original(name):
    raw = (FOLDER / f"characteristic-{name}.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[name], name)
    return json.loads(raw)


def members(data, manifest):
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for item in archive:
            name = item.name
            require(item.isfile() and name in manifest and name not in result, name)
            require(item.size == manifest[name]["bytes"], name)
            result[name] = pinned(archive.extractfile(item).read(), manifest[name], name)
    require(result.keys() == manifest.keys(), "archive coverage")
    return result


def read_archive(report):
    archive = report["archive"]
    path = FOLDER / archive["name"]
    data = pinned(path.read_bytes(), archive, path.name)
    files = members(data, archive["members"])
    for name, record in report.get("observed", {}).items():
        pinned(files[name], record, name)
    return files


def output(files, folder, name, record):
    path = f"{folder}/outputs/{name}"
    raw = pinned(files[path], record["workflow"]["outputs"][name], path)
    result = json.loads(raw)
    require(result == record["result"] and result["passed"], path)
    return result


def read_cases(files, source, plan, receipts=None):
    physical = json.loads(files["physical.json"])
    reviews = json.loads(files["reviews/summary.json"])
    require(physical["passed"] and not physical["errors"] and not reviews["errors"], "workflow errors")
    require(reviews["review_revision"] == source["review_source"], "review revision")
    keys = physical["results"].keys()
    require(keys == reviews["results"].keys(), "case reviews")
    if receipts is not None:
        require(keys == receipts.keys(), "raw output receipts")
    cases = {}
    for key in keys:
        native = physical["results"][key]
        review = reviews["results"][key]
        flow = native["workflow"]
        # Pilot and fine workflows predate the explicit 'original' mesh label.
        prior = receipts is None
        name = key.replace("-", "-original-", 1) if prior else key
        path = key if prior else f"native/{key}"
        run = output(files, path, "result.json", native)
        check = output(files, f"reviews/{key}", "review.json", review)
        selected = plan["cases"]["f02-" + name]["characteristic"]
        selection = selected["selection"]
        require(run["complete"] and selection == run["selection"] == check["selection"], name)
        require(all(selection[k] == v for k, v in source.items() if k != "review_source"), name)
        require(check["original"] == flow["uuid"] and run["measurements"] == check["measurements"],
                name + " independent review")
        ids = {"physical": flow["uuid"], "review": review["workflow"]["uuid"]}
        if prior:
            require(ids == {"physical": selected["physical"], "review": selected["reviewer"]}, name)
            for artifact, record in flow["outputs"].items():
                pinned(files[f"{path}/outputs/{artifact}"], record, name + " " + artifact)
        else:
            require(selected["workflow"] == flow["workflow"], name)
            require(all(flow[k] == v for k, v in receipts[key].items()), name + " receipts")
        require(run["native_output_sha256"] == flow["outputs"]["native.bin"]["sha256"], name)
        require(all(flow["outputs"][k]["sha256"] == v for k, v in run["artifacts"].items()), name)
        cases[name] = (ids, selection, check["measurements"])
    return cases


def read_evidence():
    q = original("qualification")
    pinned(F01.read_bytes(), q["f01"], "F01 qualification")
    record = q["verified_report"]
    report = json.loads(pinned((FOLDER / record["name"]).read_bytes(), record, "campaign report"))
    require(q["f02_qualified"] and not q["m2c_qualified"] and report["all_registered_gates_passed"],
            "qualification scope")
    for key in ("source", "scope", "campaign", "observed", "closed_cases", "passing_ladders",
                "m2c_qualified"):
        require(q[key] == report[key], key)
    require(all(report["archive"][k] == v for k, v in q["verified_archive"].items()), "archive")
    files = read_archive(report)
    plan = json.loads(files["plan.json"])
    require(plan["source"] == q["source"], "source")
    require(plan["original_rigid_drift"] == 1e-10 and plan["original_sphere_order"] == 1.8
            and plan["original_tube_test"] == "fine upper error below coarse lower error at each refinement",
            "original gates")
    cases = read_cases(files, q["source"], plan, report["raw_output_pins"])
    require(len(cases) == plan["submitted_cases"] == q["newly_executed_cases"] == 130, "new cases")
    for kind, count in (("pilot", 10), ("fine", 4)):
        earlier = original(kind + "-results")
        require(earlier["source"] == q["source"], kind)
        previous = read_archive(earlier)
        old_cases = read_cases(previous, q["source"], plan)
        require(len(old_cases) == count and cases.keys().isdisjoint(old_cases), kind + " coverage")
        cases.update(old_cases)
        if kind == "fine":
            fine = previous
    require(plan["reused_cases"] == q["carried_same_identity_cases"] == 14, "reused cases")
    require({"f02-" + key for key in cases} == plan["cases"].keys(), "plan coverage")
    ladders = read_ladders(files, fine)
    return q, cases, ladders


def read_ladders(files, fine):
    current = json.loads(files["ladders/summary.json"])
    earlier = json.loads(fine["ladders/summary.json"])
    for summary in (current, earlier):
        require(summary["passed"] and not summary["errors"], "ladder errors")
    prior = {"f02-" + k.replace("-", "-original-", 1): k for k in earlier["results"]}
    require(len(prior) == 4 and sorted(prior) == sorted(current["prior_same_workflow_ids"]),
            "inherited ladders")
    result = {}
    for name, record in current["results"].items():
        if name in prior:
            family = prior[name]
            require(record == earlier["results"][family], name + " original reduction")
            row = output(fine, f"ladders/{family}", "result.json", record)
        else:
            family = name.removeprefix("f02-")
            # The original allocation for this reduction remained pending.
            path = f"ladders/{name}" + ("/recovery" if name == RECOVERED else "")
            row = output(files, path, "result.json", record)
        require(row["complete"] and row["selection"]["family"] == family, name + " identity")
        result[name] = row
    return result


def close_pair(saved, expected):
    return len(saved) == 2 and all(math.isclose(x, y, rel_tol=0, abs_tol=1e-12)
                                   for x, y in zip(saved, expected))


def trend(errors, sphere):
    require(len(errors) == 3 and all(0 < lo <= hi < math.inf for lo, hi in errors),
            "magnetic L1 intervals")
    lower = math.log2(errors[0][0] / errors[2][1]) / 2
    upper = math.log2(errors[0][1] / errors[2][0]) / 2
    decreases = [errors[i + 1][1] < errors[i][0] for i in (0, 1)]
    if sphere:
        require(lower >= 1.8, "sphere order")
    else:
        require(all(decreases), "strict tube decreases")
    return (lower, upper), decreases


def reduce_family(row, cases, motion, mesh, field):
    family = f"{motion}-{mesh}-{field}".replace("_", "-")
    selection = row["selection"]
    require(set(selection["levels"]) == {str(side) for side in SIDES}, family + " levels")
    errors, drifts = [], []
    for side in SIDES:
        key = f"{family}-n{side}"
        ids, case, measurements = cases[key]
        require(selection["levels"][str(side)] == ids, key + " workflow identity")
        require((case["motion"], case["mesh"], case["field"], case["n"]) ==
                (motion, mesh, field, side), key + " case identity")
        require(all(case[k] == v for k, v in selection["lineage"].items()), key + " source")
        errors.append(measurements["magnetic_l1"])
        drifts.append([measurements["max_discrete_a_change"], measurements["max_discrete_b_change"]])
    require(row["magnetic_l1"] == errors and row["component_drifts"] == drifts, family + " inputs")
    if motion == "comoving":
        require(row["comoving_drift_passed"] and all(0 <= v <= 1e-10 for pair in drifts for v in pair),
                family + " drift")
    orders, decreases = trend(errors, field == "sphere")
    saved = row["trend"]
    require(saved["passed"] and close_pair(saved["order_interval"], orders), family + " order")
    require(decreases == saved["adjacent_errors_strictly_decrease"], family + " decreases")
    return orders[0]


def verify(q, cases, ladders):
    require(len(cases) == q["closed_cases"] == 144, "cases")
    require(len(ladders) == q["passing_ladders"] == 48, "ladders")
    orders, tubes = [], 0
    for motion, mesh, field in itertools.product(
        ("fixed", "deforming", "comoving"), ("original", "regular", "fresh-a", "fresh-b"),
        ("sphere", "tube_x", "tube_y", "tube_z"),
    ):
        name = f"f02-{motion}-{mesh}-{field}".replace("_", "-")
        require(name in ladders, name)
        lower = reduce_family(ladders[name], cases, motion, mesh, field)
        if field == "sphere":
            orders.append(lower)
        else:
            tubes += 1
    bounds = [min(orders), max(orders)]
    require(close_pair(q["lower_sphere_order"], bounds), "sphere order bounds")
    require(len(orders) == q["sphere_families"] and tubes == q["tube_families"]
            and 2 * tubes == q["strict_tube_decreases"], "family counts")
    return {"qualification": q["qualification"], "cases": len(cases), "ladders": len(ladders),
            "lower_sphere_order": bounds, "strict_tube_decreases": 2 * tubes,
            "m2c_qualified": q["m2c_qualified"]}


if __name__ == "__main__":
    print(json.dumps(verify(*read_evidence()), allow_nan=False, indent=2))
