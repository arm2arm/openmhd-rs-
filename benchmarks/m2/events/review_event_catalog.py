"""Verify the original periodic family of time-integrated face fluxes and its prerequisites."""

import argparse
import ast
import gzip
import io
import json
import tarfile
from collections import Counter
from itertools import permutations, product
from pathlib import Path

from event_flux_job import MAX_PARTS, PART_BYTES, SOURCES, part
from review_area import digest
from review_event_ledger import LABELS, LEVELS, verify_ledger
from review_mass import BASE_FILES
from s20_reference import encode, need


def identity(data):
    return {"bytes": len(data), "sha256": digest(data)}


def archive(path, sha):
    data = path.read_bytes()
    need(digest(data) == sha, str(path))
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(data)), mode="r:") as ar:
        members = ar.getmembers()
        need(
            all(m.isfile() for m in members)
            and len({m.name for m in members}) == len(members),
            "original regular and unique archive members",
        )
        return {m.name: ar.extractfile(m).read() for m in members}


def prior_archives(locations, proofs):
    result = {}
    need(set(proofs) == {"a", "m", "s"}, "three original reductions")
    for group, loc in locations.items():
        idx = json.loads((loc / "index.json").read_bytes())
        sha = idx["sha256" if group == "a" else "archive_sha256"]
        result[group] = idx, archive(loc / "evidence.tar.gz", sha)
        if group == "p":
            continue
        proof = proofs[group]
        raw = (loc / "family.json").read_bytes()
        summary = json.loads(raw)
        record = json.loads((loc / "reduction.json").read_bytes())
        terminal, service = record["terminal"], record["receipt"]
        need(
            proof == {"uuid": terminal["id"], "archive": sha, "sha256": digest(raw)}
            and terminal["status"] == "finished"
            and terminal["version"] == 1
            and terminal["id"] == service["uuid"]
            and terminal["workflow"] == service["workflow"]
            and service["outputs"]["family.json"] == identity(raw)
            and record["source"] == summary["source"] == idx["source"]
            and summary["passed"] is True,
            "original family and acquisition " + group,
        )
    return result


def inputs_for(key, group_archives):
    uuids = {}
    data = {}
    for group, names in (
        ("p", ("literal", "certificate")),
        ("a", ("area",)),
        ("m", ("mass",)),
        ("s", ("surface", "comparison")),
    ):
        idx, ar = group_archives[group]
        row = idx["cases"][key]
        uid = row["workflow"]["uuid"] if group == "p" else row["uuid"]
        service = json.loads(
            ar[key + ("/result.json" if group == "p" else "/service.json")]
        )
        term = json.loads(ar[key + "/terminal.json"])
        need(
            uid == term["id"] == service["uuid"]
            and term["status"] == "finished"
            and term["version"] == 1
            and term["workflow"] == service["workflow"],
            "original input workflow " + key,
        )
        uuids[group] = uid
        for name in names:
            path = name + ".json"
            raw = ar[key + "/" + path]
            need(service["outputs"][path] == identity(raw), "original input " + path)
            data[path] = raw
    for g in ("s", "m"):
        row = group_archives[g][0]["cases"][key]
        need(
            row["presence_uuid"] == uuids["p"] and row["area_uuid"] == uuids["a"],
            "same original case",
        )
    return uuids, data


def original_job(key, role, files, idx, input_data, selectors):
    job, upload, spec, svc, term, witness = (
        json.loads(files[n])
        for n in (
            "job.json",
            "inputs.json",
            "reana.yaml",
            "service.json",
            "terminal.json",
            "witness.json",
        )
    )
    uid = term["id"]
    need(
        uid == upload["uuid"] == svc["uuid"]
        and term["workflow"] == svc["workflow"]
        and term["status"] == "finished"
        and term["version"] == 1
        and svc["spec"] == digest(files["reana.yaml"])
        and svc["inputs"] == digest(files["inputs.json"])
        and job["schema"] == "openmhd-s20-space-time-job-v1"
        and job["sources"] == idx["files"]
        and job["source"] == idx["source"]
        and job["selectors"] == selectors
        and job["role"] == role
        and witness["job"] == job
        and witness["passed"] is True
        and witness["log_sha256"] == digest(files["job.log"]),
        "original workflow, source, and command output " + key,
    )
    sources = {
        n: identity((Path(__file__).resolve().parent / n).read_bytes()) for n in SOURCES
    }
    actual = {
        **sources,
        **{n: identity(raw) for n, raw in input_data.items()},
        **{n: identity(files[n]) for n in ("job.json", "reana.yaml")},
    }
    need(
        upload["files"] == actual
        and set(spec["inputs"]["files"]) == set(actual) - {"reana.yaml"}
        and svc["outputs"]["witness.json"] == identity(files["witness.json"])
        and svc["outputs"]["job.log"] == identity(files["job.log"]),
        "received original uploads and outputs " + key,
    )
    workers = (
        4
        if role == "exchange"
        else 2
        if job.get("selector") == "test_two_workers_preserve_all_bin_words_and_order"
        else 1
    )
    timeout = 43200 if role == "exchange" else 1200
    (step,) = spec["workflow"]["specification"]["steps"]
    expected = {"witness.json", "job.log"}
    if role == "exchange":
        expected.update(part(i) for i in range(MAX_PARTS))
    need(
        set(svc["outputs"]) == set(spec["outputs"]["files"]) == expected
        and step["commands"]
        == [
            f"env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS={workers} timeout {timeout} python3 -B event_flux_job.py"
        ]
        and step["compute_backend"] == "kubernetes"
        and step["kubernetes_cpu_request"]
        == step["kubernetes_cpu_limit"]
        == str(workers)
        and step["kubernetes_memory_limit"] == ("16Gi" if role == "exchange" else "2Gi")
        and job["workers"] == workers
        and job["parent"] == (None if role == "import" else idx["preflight"]),
        "independent resource declaration and original parent " + key,
    )
    return uid, job, svc, witness


def physical_ledger(path, row, w, service):
    blob = path.read_bytes()
    record = w["ledger"]
    raw = gzip.decompress(blob)
    need(
        row["bytes"] == len(blob) == record["gzip_bytes"]
        and row["sha256"] == digest(blob) == record["gzip_sha256"]
        and record["raw_bytes"] == len(raw)
        and record["raw_sha256"] == digest(raw),
        "unmodified full ledger",
    )
    pieces = {
        part(i): identity(blob[j : j + PART_BYTES])
        for i, j in enumerate(range(0, len(blob), PART_BYTES))
    }
    need(
        0 < len(pieces) <= MAX_PARTS
        and pieces == record["parts"]
        and all(
            service["outputs"][part(i)] == pieces.get(part(i), identity(b""))
            for i in range(MAX_PARTS)
        ),
        "every downloaded compressed part and padding",
    )
    return json.loads(raw)


def verify(directory, parents):
    idx = json.loads((directory / "index.json").read_bytes())
    base = Path(__file__).resolve().parent
    need(
        idx["files"] == {n: digest((base / n).read_bytes()) for n in SOURCES},
        "actual immutable source",
    )
    (cls,) = [
        c
        for c in ast.parse((base / "test_s20_event_flux.py").read_bytes()).body
        if isinstance(c, ast.ClassDef) and c.name == "EventFluxTests"
    ]
    selectors = sorted(
        m.name
        for m in cls.body
        if isinstance(m, ast.FunctionDef) and m.name.startswith("test_")
    )
    need(
        len(selectors) == len(set(selectors)) == 14
        and set(selectors) == set(idx["controls"]),
        "exact original controls",
    )
    tests = {f"t{i:02d}": sel for i, sel in enumerate(selectors)}
    cases = idx["cases"]
    priors = prior_archives(parents, idx["original_proofs"])
    periodic = {
        k: r["case"]
        for k, r in priors["a"][0]["cases"].items()
        if r["case"]["periodic"]
    }
    need(
        set(cases)
        == set(periodic)
        == set(priors["s"][0]["cases"])
        == set(priors["m"][0]["cases"])
        and len(cases) == 54
        and {
            (p["epsilon_exponent"], p["centre_shift_1024"], tuple(p["permutation"]))
            for p in periodic.values()
        }
        == set(product((9, 16, 28), (-1, 0, 1), permutations(range(3)))),
        "54 original periodic paths across size, shift and axis permutation",
    )
    need(
        {p.name for p in (directory / "ledgers").iterdir()}
        == {key + ".json.gz" for key in cases},
        "complete original ledger inventory",
    )
    originals = archive(directory / "workflows.tar.gz", idx["workflows_sha256"])
    roles = {
        "import": "import",
        **dict.fromkeys(tests, "test"),
        **dict.fromkeys(cases, "exchange"),
    }
    need(
        set(originals) == {k + "/" + n for k in roles for n in BASE_FILES},
        "complete original workflow evidence",
    )
    old_controls = {
        "errors": {},
        "originals": {k: idx["controls"][s] for k, s in tests.items()},
    }
    controls_sha = digest(encode(old_controls))
    uids = set()
    values = {}
    precision = Counter()
    for key, role in roles.items():
        files = {n: originals[key + "/" + n] for n in BASE_FILES}
        if role == "exchange":
            upstream, material = inputs_for(key, priors)
        else:
            upstream, material = {}, {}
        uid, job, service, w = original_job(key, role, files, idx, material, selectors)
        need(uid not in uids, "one distinct workflow per case or control")
        uids.add(uid)
        if role == "import":
            need(
                uid == idx["preflight"]
                and w["methods_executed"] == 0
                and w["paths_compiled"] == len(SOURCES),
                "import-only parent",
            )
        elif role == "test":
            sel = tests[key]
            need(
                job["selector"] == sel
                and idx["controls"][sel]
                == {"uuid": uid, "witness": digest(files["witness.json"])}
                and w["methods_executed"] == 1
                and sel.encode() in files["job.log"]
                and all(
                    w[n] == 0
                    for n in (
                        "errors",
                        "failures",
                        "skips",
                        "unexpected_successes",
                        "expected_failures",
                    )
                ),
                "one passing selected method",
            )
        else:
            row = cases[key]
            pins = {n: digest(b) for n, b in material.items()}
            data = {n[:-5]: json.loads(b) for n, b in material.items()}
            need(
                row["case"] == job["case"] == periodic[key]
                and all(
                    data["literal"][k] == periodic[key][k]
                    for k in (
                        "periodic",
                        "epsilon_exponent",
                        "centre_shift_1024",
                        "permutation",
                    )
                )
                and row["uuid"] == uid
                and row["originals"]
                == job["originals"]
                == {
                    "workflows": upstream,
                    "proofs": idx["original_proofs"],
                    "controls_sha256": controls_sha,
                }
                and job["inputs"] == pins
                and w["reference_ok"] is True
                and w["gaussian_ok"] is True
                and w["methods_executed"] == 0
                and w["snapshot_checks"] == 138
                and w["relative_issues"] == []
                and data["comparison"]["passed"] is True
                and data["comparison"]["surface_sha256"] == pins["surface.json"],
                "same case, four originals, six actual inputs and 138 snapshot checks "
                + key,
            )
            doc = physical_ledger(
                directory / "ledgers" / (key + ".json.gz"), row, w, service
            )
            values[key] = verify_ledger(doc, data, pins)
            precision[values[key]["precision_digits"]] += 1
    bins = len(cases) * sum(n for n, _ in LEVELS)
    return {
        "schema": "s20-space-time-event-family-v1",
        "source": idx["source"],
        "passed": True,
        "physical_cases": len(cases),
        "controls": len(tests),
        "original_workflows": len(uids),
        "bins": bins,
        "gaussian_bin_integrals": bins * len(LABELS),
        "snapshot_checks": len(cases) * 138,
        "maximum_gaussian_allowance_fraction": max(
            v["maximum_gaussian_allowance_fraction"] for v in values.values()
        ),
        "precision_digits": dict(precision),
        "cases": values,
        "global_component_scales": "pending coupled initial-state normalization",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "presence", "area", "mass", "surface", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    summary = verify(
        args.directory,
        {"p": args.presence, "a": args.area, "m": args.mass, "s": args.surface},
    )
    args.output.write_bytes(encode(summary))
