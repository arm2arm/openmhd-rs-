"""Authenticated Athena++ blast endpoints and paired common-grid comparisons."""
import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tarfile


ORIGINAL = "linear-0.03125"
LINEAR = "linear-0.0625"
DONOR = "donor-0.0625"
MOTIONS = ("fixed", "planes", "boost")
TRIANGLE = 1e-11
BUILD = "5b2c755fbdc365e4bf334b10018febc5011e0e0c2647d333608a4ac0ae0abac2"
# Pin the verification records. Each binds the complete archive and its members.
HALF = "ct-blast-conservative-db7f8bffba"
FLUX = "ct-blast-flux-34ab65234c"
WORKSPACE = "ct-workspace-refinement-20261203"
PINS = {
    HALF: "46074e1f22bff1587188f92d051d3a89e60080025553c277f76e619789f1445d",
    FLUX: "857283112ca0498ca4d1de39e446fe39a15b9953fde9cfb00dd3c5f3dcf190d7",
    WORKSPACE: "aedc3e8080ff74b0b643e68865e57146f538a963c0e45de456b8f2d56235f734",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def inventory(n):
    require(type(n) is int and n in (8, 16), "unsupported CT grid")
    # Archive, receipt prefix, native table prefix, cycle, reconstruction order.
    result = {ORIGINAL: (HALF, f"n{n}/outputs/", f"n{n}/", {8: 70, 16: 149}[n], 2)}
    if n == 8:
        for label, method, cycles, order in ((LINEAR, "linear", 35, 2), (DONOR, "donor", 34, 1)):
            path = f"hlle-{method}/outputs/"
            result[label] = (FLUX, path, path, cycles, order)
    else:
        result[LINEAR] = (WORKSPACE, "blast/n16/outputs/", "blast/n16/tables/", 75, 2)
    return result


def pin(data):
    return dict(bytes=len(data), sha256=sha256(data).hexdigest())


def members(verification, payload, expected):
    require(sha256(verification).hexdigest() == expected, "changed CT verification")
    record = json.loads(verification)["archive"]
    require(all(record[k] == v for k, v in pin(payload).items()), "changed CT archive")
    output = {}
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        for item in archive:
            require(item.isfile() and item.name not in output and item.name in record["members"],
                    "unexpected CT archive member")
            data = archive.extractfile(item).read()
            require(pin(data) == record["members"][item.name], "changed CT member " + item.name)
            output[item.name] = data
    require(output.keys() == record["members"].keys(), "missing CT archive member")
    return output


def tables(files, prefix, native, cycles, original):
    require(set(native["snapshots"]) == {"initial", "endpoint"}, "CT snapshot inventory")
    result = []
    for j, name in enumerate(("initial", "endpoint")):
        event = native["snapshots"][name]
        blob = files[prefix+name+".tab.gz"]
        require(event["time"] == j*.02 and event["cycle"] == j*cycles
                and pin(blob) == event["compressed_table"], "CT clock or compressed bytes")
        data = gzip.decompress(blob)
        require(pin(data) == event["table"] == native["tables"][f"c03.block0.initial.{j:05}.tab"],
                "CT native table digest")
        result.append(data)
    require(original is None or result[0] == original, "different cycle-zero table")
    return result


def budget(drift, response, pressure):
    require(len(drift) == 5 and all(0 <= v <= 1e-10 for v in drift)
            and math.isfinite(response) and response > 0
            and math.isfinite(pressure) and pressure > 3.469446951953614e-18,
            "CT material drift, pressure response or pressure floor")


def references(n):
    """Return the endpoint arrays and their identities, in the same order as inventory()."""
    from review_c03_fields import ct_endpoint, difference
    from review_evolution import initial_scales

    root = Path(__file__).resolve().parents[5]/"tests/reference/m2c_c03_initial"
    archives, grids, metadata = {}, {}, {}
    original = None
    for label, (source, receipt, prefix, cycles, order) in inventory(n).items():
        if source not in archives:
            folder = root/source
            raw = (folder/"evidence.tar.gz").read_bytes()
            files = members((folder/"verification.json").read_bytes(), raw, PINS[source])
            archives[source] = files, sha256(raw).hexdigest()
        files, archive_hash = archives[source]
        native = json.loads(files[receipt+"result.json"])
        review = json.loads(files[receipt+("probe-review.json" if source == FLUX else "ct-review.json")])
        case, execution = native["case"], native["command"]
        log = files[receipt+"run.log"]
        require(case["fixture"] == "periodic-blast-v1" and case["target_time"] == "0.02"
                and case["n"] == n and case["flux"] == "hlle" and case["xorder"] == order
                and case["cfl_number"] == label.split("-")[1] and case["build"]["sha256"] == BUILD
                and case["input"] == native["applied_input"] and not case["calibration"]
                and execution["returncode"] == 0 and execution["timed_out"] is False
                and "time/nlim=-1" in execution["argv"] and pin(log) == native["log"]
                and b"Terminating on time limit" in log.splitlines(), "wrong CT run")
        require(review["time"] == .02 and review["cycle"] == cycles and review["passed"] is True
                and review["checks"] == dict(material_budget=True, pressure_response=True,
                                             strictly_above_default_pressure_floor=True),
                "failed or mismatched CT audit")
        budget(review["normalized_material_drift"], review["component_l1_change"]["press"],
               review["diagnostics"]["endpoint"]["min_pressure"])
        original, final = tables(files, prefix, native, cycles, original)
        start, first = ct_endpoint(original, n, 0., 0)
        end, last = ct_endpoint(final, n, .02, cycles)
        # Match review_ct_workspace.py: the first five channels are material
        # averages in its native order, before any restriction or remapping.
        a, b = [v[..., :5].mean(axis=(0, 1, 2)).tolist() for v in (start, end)]
        drift = [abs(x-y)/s for x, y, s in zip(a, b, initial_scales(a))]
        response = difference(end, start)["press"]
        budget(drift, response, last["min_pressure"])
        grids[label] = end
        metadata[label] = dict(source=source, verification_sha256=PINS[source],
                               archive_sha256=archive_hash, members=len(files), prefix=prefix,
                               receipt=receipt, build_sha256=BUILD, cfl=case["cfl_number"],
                               xorder=order, cycles=cycles, initial=first, endpoint=last,
                               tables=native["snapshots"], normalized_material_drift=drift,
                               pressure_l1_change=response)
    return grids, metadata


def motion(errors, distance):
    """Change in distance to one reference, signed as moving minus fixed."""
    require(set(errors) == set(MOTIONS) and "magnetic_vector" in distance
            and all(row.keys() == distance.keys() for row in errors.values())
            and all(math.isfinite(x) and x >= 0 for row in (*errors.values(), distance)
                    for x in row.values()), "invalid common-grid norms")
    delta = {k: errors["planes"][k]-errors["fixed"][k] for k in distance}
    fixed, change = errors["fixed"]["magnetic_vector"], delta["magnetic_vector"]
    return dict(errors, planes_minus_fixed=delta, magnetic_sign=(change > 0)-(change < 0),
                magnetic_reduction_percent=-100*change/fixed if fixed else None,
                triangle_slack=distance["magnetic_vector"]-abs(change))


def report(n, grids, refs, norm):
    """Use the same reference for each motion and the same motion for each CT pair."""
    expected = inventory(n)
    require(set(grids) == set(MOTIONS) and refs.keys() == expected.keys(), "incomplete clock pairing")
    rust = dict(planes_minus_fixed=norm(grids["planes"], grids["fixed"]),
                boost_minus_planes=norm(grids["boost"], grids["planes"]))
    rows, failed = {}, []
    for label in expected:
        errors = {key: norm(grids[key], refs[label]) for key in MOTIONS}
        rows[label] = motion(errors, rust["planes_minus_fixed"])
        if rows[label]["triangle_slack"] < -TRIANGLE:
            failed.append(label+" motion triangle")
    contrasts = {"linear_clock": (LINEAR, ORIGINAL)}
    if n == 8:
        contrasts["reconstruction"] = (DONOR, LINEAR)
    ct, slacks = {}, {}
    for pair, (a, b) in contrasts.items():
        ct[pair] = norm(refs[a], refs[b])
        gap = ct[pair]["magnetic_vector"]
        require(math.isfinite(gap) and gap >= 0, "invalid CT distance")
        slacks[pair] = {m: gap-abs(rows[a][m]["magnetic_vector"]-rows[b][m]["magnetic_vector"])
                        for m in MOTIONS}
        if min(slacks[pair].values()) < -TRIANGLE:
            failed.append(pair+" CT triangle")
    return dict(rust_l1=rust, ct_l1=ct, ct_triangle_slack=slacks, cases=rows,
                triangle_limit=TRIANGLE, passed=not failed, failed=failed)


def compare(grids, refs):
    """Compare already remapped Rust fields and native CT cells in one rest chart."""
    from review_c03_fields import check_fields, difference
    from review_c03_accuracy import finite_norms

    n = grids["fixed"].shape[0]
    for field in (*grids.values(), *refs.values()):
        check_fields(field, n)
    return report(n, grids, refs, lambda a, b: finite_norms(difference(a, b)))
