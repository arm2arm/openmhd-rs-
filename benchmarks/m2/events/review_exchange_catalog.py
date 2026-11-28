"""Join physical DE exchange outputs to the original REANA builds, paths and flux intervals."""

import argparse
import gzip
import itertools
import json
from fractions import Fraction as F
from pathlib import Path

from review_exchange_path import FIELD_ORDER, NAMES, interval_error, sha, word_number
from review_plane_catalog import args_for, load_archive, need, pieces

CASE = "p-28-1-012"


def check_service(files, prefix, seen):
    def body(key):
        return files[prefix + "/" + key]

    terminal, issued, result = [
        json.loads(body(k + ".json")) for k in ("terminal", "inputs", "result")
    ]
    spec = body("reana.yaml")
    steps = json.loads(spec)["workflow"]["specification"]["steps"]
    uid = terminal["id"]
    need(
        terminal["status"] == "finished"
        and terminal["version"] == 1
        and issued["uuid"] == result["uuid"] == uid
        and uid not in seen
        and result["workflow"] == terminal["workflow"]
        and result["spec"] == sha(spec) == issued["files"]["reana.yaml"]["sha256"]
        and result["inputs"] == sha(body("inputs.json")),
        "unique finished workflow and original inputs " + prefix,
    )
    need(
        len(steps) == 1
        and steps[0]["kubernetes_cpu_request"]
        == steps[0]["kubernetes_cpu_limit"]
        == "1"
        and steps[0]["kubernetes_memory_limit"] == "4Gi",
        prefix + " resources",
    )
    seen.add(uid)
    return uid, issued["files"], result["outputs"]


def coverage(raw, certificate, level, branch, witness):
    """Measure the largest time gap including both algebraic contact endpoints."""
    scale = 1 << 20
    (a, b), (c, d) = [tuple(map(F, row)) for row in certificate["root_s_bounds"]]
    width_lo, width_hi = c - b, d - a
    need(0 < a <= b < c <= d < 1 and width_lo > 0, "positive certified contact width")
    floor = lambda x: x.numerator // x.denominator
    ceiling = lambda x: -floor(-x)
    first = floor(a * scale) + 1
    last = ceiling(d * scale) - 1
    need(
        first == floor(b * scale) + 1 and last == ceiling(c * scale) - 1,
        "finest eligible tick range",
    )
    positive = []
    epochs = []
    for line in raw.splitlines():
        if line.startswith(b"FACE "):
            words = line.split()
            positive.append(int(words[1]))
            epochs.append(words[2].decode())
            need(
                [s.decode() for s in words[3:5]] == certificate["pair"],
                "positive rate owner key",
            )
    need(
        positive == sorted(set(positive))
        and all(first <= k <= last for k in positive)
        and all(
            k % (scale >> level) == 0 or (branch == "witness" and k == witness)
            for k in positive
        ),
        "observed eligible positive time tags",
    )
    if positive:
        times = [F(t, scale) for t in positive]
        largest_middle = max(
            (y - x for x, y in itertools.pairwise(times)), default=F(0)
        )
        largest = (
            max(times[0] - b, c - times[-1], largest_middle),
            max(times[0] - a, d - times[-1], largest_middle),
        )
        span = times[-1] - times[0]
        max_gap = (largest[0] / width_hi, min(1, largest[1] / width_lo))
        sampled_span = (span / width_hi, min(1, span / width_lo))
    else:
        max_gap = (1, 1)
        sampled_span = (0, 0)
    count = last - first + 1
    need(count > 0 and 0 <= len(positive) <= count, "admissible target clock count")
    return {
        "disposition": "covered" if positive else "EventCoverageMiss",
        "positive_ticks": positive,
        "geometry_epochs": epochs,
        "eligible_finest_ticks": count,
        "sampled_tick_fraction": len(positive) / count,
        "sampled_span_fraction_bounds": [str(v) for v in sampled_span],
        "largest_unsampled_gap_fraction_bounds": [str(v) for v in max_gap],
    }


def verify(catalog):
    index = json.loads(catalog.read_bytes())
    folder = catalog.parent
    files = load_archive(
        catalog.with_suffix(".tar.gz"), index["sha256"], index["files"]
    )
    gates = json.loads(files["gates.json"])
    controls = json.loads((folder / "controls.json").read_bytes())
    parent = load_archive(
        folder / "controls.tar.gz", controls["sha256"], controls["members"]
    )
    build = json.loads(parent["build/build.json"])
    prog = build["programs"]["kinetic-exchange3"]
    build_service = json.loads(parent["build/service.json"])
    need(
        build["source"] == controls["source"] == index["source"]
        and build_service["uuid"] == controls["build"] == gates["controls"]["build"]
        and controls["tests"] == gates["controls"]["tests"]
        and len(set(controls["tests"].values())) == 21
        and sha(parent["build/build.json"])
        == build_service["outputs"]["outputs/kinetic/build.json"]["sha256"]
        and controls["sha256"] == gates["controls"]["archive"],
        "release build and original test packet",
    )
    original = gates["scientific_references"]["sha256"]
    need(
        set(original) == {"literal", "certificate", "area", "mass"}
        and all(
            sha(files["original/" + k + ".json"]) == v for k, v in original.items()
        ),
        "reference body hashes",
    )
    p, a, m = [
        json.loads(files["original/" + k + ".json"])
        for k in ("literal", "area", "mass")
    ]
    need(
        a["payload_sha256"] == m["payload_sha256"] == original["literal"]
        and a["presence_certificate_sha256"] == original["certificate"]
        and m["original_area_sha256"] == original["area"]
        and p["periodic"] is True
        and p["epsilon_exponent"] == 28
        and p["centre_shift_1024"] == 0
        and p["permutation"] == [0, 1, 2]
        and index["original"] == CASE
        and not index["errors"],
        "original physical calibration selection",
    )
    seen = {controls["build"], *controls["tests"].values()}
    for name in ("positive_face", "vertex_support"):
        check = gates[name]
        need(
            check["passed"] is True
            and check["key"] == CASE
            and check["literal_sha256"] == original["literal"]
            and len({check["uuid"], check["native"]} - seen) == 2,
            "separate native and reference pilot " + name,
        )
        seen.update((check["uuid"], check["native"]))
    u = gates["scientific_references"]
    need(
        len({u["presence"], u["mass"], u["area"]} - seen) == 3,
        "distinct original references",
    )
    seen.update((u["presence"], u["mass"], u["area"]))
    values = {}
    rows = index["selected"]
    for key, row in sorted(rows.items()):
        prefix = key + "/native"
        rid, pins, outputs = check_service(files, prefix, seen)
        job = json.loads(files[prefix + "/case.json"])
        native = json.loads(files[prefix + "/out/result.json"])
        cmp = row["result"]
        level, branch = cmp["level"], cmp["branch"]
        need(
            branch in ("uniform", "witness")
            and type(level) is int
            and 8 <= level <= 20
            and row["key"] == key == CASE + "-" + branch[0] + str(level)
            and rid == row["native"]
            and job == native["case"]
            and job["key"] == key
            and job["source"] == job["protocol"] == index["source"]
            and job["program"] == "kinetic-exchange3"
            and job["seconds"] == 7200
            and job["build"] == controls["build"]
            and job["binary"] == prog["sha256"]
            and job["runner"] == pins["run.py"]["sha256"]
            and prog["compressed_sha256"]
            == pins["program.gz"]["sha256"]
            == build_service["outputs"]["outputs/kinetic/kinetic-exchange3.gz"][
                "sha256"
            ]
            and job["args"]
            == [
                str(level),
                branch,
                *[p["field_parameters"][k] for k in FIELD_ORDER],
                *args_for(p, inventory=False),
            ]
            and set(pins) == {"run.py", "program.gz", "case.json", "reana.yaml"}
            and pins["case.json"]["sha256"] == sha(files[prefix + "/case.json"])
            and native["returncode"] == 0
            and native["timed_out"] is False,
            "original binary, argv and successful native status " + key,
        )
        for name in ("result.json", "stderr.txt"):
            b = files[prefix + "/out/" + name]
            need(
                outputs[name] == {"sha256": sha(b), "bytes": len(b)},
                key + " primary " + name,
            )
        zipped = files[prefix + "/out/stdout.gz"]
        pieces(zipped, native["parts"])
        raw = gzip.decompress(zipped)
        rawhash = sha(raw)
        need(
            rawhash == native["stdout_sha256"] == cmp["raw_sha256"]
            and len(raw) == native["native_stdout_bytes"]
            and native["stderr_sha256"] == sha(files[prefix + "/out/stderr.txt"]),
            "original native streams " + key,
        )
        prefix = key + "/comparison"
        cid, rpins, routputs = check_service(files, prefix, seen)
        b = files[prefix + "/comparison.json"]
        need(
            cid == row["comparison"]
            and sha(b) == row["review_sha256"]
            and routputs == {"comparison.json": {"sha256": sha(b), "bytes": len(b)}}
            and json.loads(b) == cmp
            and cmp["originals"] == original
            and cmp["verified"] is True,
            "independently acquired reduction " + key,
        )
        mapping = files[prefix + "/parts.json"]
        parts = json.loads(mapping)
        need(
            parts["sha256"] == sha(zipped)
            and parts["bytes"] == len(zipped)
            and parts["parts"]
            == [f"raw.part{i:04d}" for i in range((len(zipped) + 649999) // 650000)]
            and set(rpins)
            == {
                "reana.yaml",
                "parts.json",
                "load.py",
                "review.py",
                "review_contact_path.py",
                *parts["parts"],
                *(k + ".json" for k in original),
            }
            and sha(mapping) == rpins["parts.json"]["sha256"]
            and all(v == rpins[k + ".json"]["sha256"] for k, v in original.items())
            and all(
                sha(files[k]) == rpins[k]["sha256"]
                for k in ("load.py", "review.py", "review_contact_path.py")
            )
            and all(
                rpins[k]["sha256"] == sha(zipped[i * 650000 : (i + 1) * 650000])
                for i, k in enumerate(parts["parts"])
            ),
            key + " exact data and reviewer inputs",
        )
        last = raw.rstrip(b"\n").rsplit(b"\n", 1)[-1].decode().split()
        need(
            len(last) == 20
            and last[0] == "EXCHANGE"
            and cmp["positive_stages"]
            == int(last[1])
            == native["counts"].get("FACE", 0)
            and cmp["knots"]
            == native["counts"]["STAGE"]
            == native["counts"]["STEP"] + 1,
            key + " actual clock and hit count",
        )
        totals = list(map(word_number, last[2:]))
        signed, absolute = totals[:9], totals[9:]
        ja, ea = interval_error(signed[0], a["area_time"])
        jm, em = interval_error(absolute[1], m["physical_mass_exchange"]["Jcent"])
        need(
            cmp["Jarea"] == ja
            and cmp["Jcent"] == jm
            and cmp["passed"] is (int(last[1]) > 0 and 100 * max(ea, em) <= 1)
            and cmp["signed"] == dict(zip(NAMES, map(float, signed)))
            and cmp["time_absolute"] == dict(zip(NAMES, map(float, absolute)))
            and absolute[0] == signed[0],
            key + " re-evaluated physical exposure gates",
        )
        visited = coverage(
            raw,
            json.loads(files["original/certificate.json"]),
            level,
            branch,
            cmp["witness_tick"],
        )
        need(
            len(visited["positive_ticks"]) == cmp["positive_stages"], "all sampled hits"
        )
        values[level, branch] = {
            "coverage": visited,
            "positive_stages": cmp["positive_stages"],
            "knots": cmp["knots"],
            "area_error_upper": float(ea),
            "mass_error_upper": float(em),
            "passed": cmp["passed"],
            "native": rid,
            "comparison": cid,
        }
    last_level = max(k[0] for k in values)
    need(
        last_level >= 10
        and set(values)
        == {(i, b) for i in range(8, last_level + 1) for b in ("witness", "uniform")},
        "complete paired refinement ladder",
    )
    for i in range(10, last_level):
        need(
            not all(values[i, b]["passed"] for b in ("witness", "uniform")),
            "ladder continued past the registered criterion",
        )
    return {
        "schema": "m2c-transient-analytic-exchange-ladder-v1",
        "source": index["source"],
        "review": index["review_source"],
        "case": CASE,
        "levels": {
            i: {b: values[i, b] for b in ("uniform", "witness")}
            for i in range(8, last_level + 1)
        },
        "last_level": last_level,
        "both_within_one_percent": all(
            values[last_level, b]["passed"] for b in ("uniform", "witness")
        ),
        "face_event": {
            "pair": a["pair"],
            "image": a["image"],
            "component": 0,
            "certificate_sha256": original["certificate"],
        },
        "native_cases": len(rows),
        "control_workflows": len(controls["tests"]),
        "raw_sha256": index["sha256"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = verify(args.index)
    args.output.write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
