"""Check the original native inventory and independent rational path reductions as a closed catalog."""

import argparse
import gzip
import hashlib
import io
import json
import tarfile
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load_archive(p, manifest, body_map=None):
    b = p.read_bytes()
    need(sha(b) == manifest, str(p))
    files = {}
    with tarfile.open(fileobj=io.BytesIO(b), mode="r|gz") as ar:
        for item in ar:
            need(item.isfile() and item.name not in files, item.name)
            files[item.name] = ar.extractfile(item).read()
    if body_map is not None:
        need(
            {n: sha(v) for n, v in files.items()} == body_map,
            "archive membership and bytes",
        )
    return files


def job(files, key, index, seen, memory):
    def data(n):
        return files[key + "/" + n]

    term, svc, inputs = [
        json.loads(data(n)) for n in ("terminal.json", "service.json", "inputs.json")
    ]
    uid = term["id"]
    need(
        term["status"] == "finished"
        and term["version"] == 1
        and uid == index == svc["uuid"] == inputs["uuid"]
        and uid not in seen,
        key + " finished version",
    )
    seen.add(uid)
    need(
        svc["workflow"] == term["workflow"]
        and svc["spec"] == sha(data("reana.yaml"))
        and svc["inputs"] == sha(data("inputs.json")),
        key + " workflow links",
    )
    pins = inputs["files"]
    need(pins["reana.yaml"]["sha256"] == sha(data("reana.yaml")), key + " spec")
    steps = json.loads(data("reana.yaml"))["workflow"]["specification"]["steps"]
    need(
        len(steps) == 1
        and steps[0]["kubernetes_cpu_request"]
        == steps[0]["kubernetes_cpu_limit"]
        == "1"
        and steps[0]["kubernetes_memory_limit"] == memory,
        key + " single-case resources",
    )
    return svc, pins


def pieces(packed, parts):
    keys = sorted(parts)
    need(
        keys and keys == [f"stdout.part{i:04d}" for i in range(len(keys))],
        "native part map",
    )
    n = 0
    for key in keys:
        end = n + parts[key]["bytes"]
        need(sha(packed[n:end]) == parts[key]["sha256"], "native output piece")
        n = end
    need(n == len(packed), "complete native output")


def args_for(p, *, inventory=True):
    args = [
        "periodic" if p["periodic"] else "bounded",
        p["dt"],
        *p["anchor"],
        *p["width"],
        *((["0" * 16] * 3 + ["100000"]) if inventory else []),
        str(len(p["sites"])),
    ]
    for s in p["sites"]:
        args.extend([s["id"], *s["position"], *s["velocity"], *map(str, s["winding"])])
    return args


def inventory_counts(counts, periodic):
    c = Counter(counts)
    need(
        c["owners"] == 69
        and c["rows"] == 69 * (69 if periodic else 68)
        and c["challenge_incidents"] == 2,
        "all 69 owners",
    )
    need(
        c["images"]
        == sum(
            c[k]
            for k in (
                "own_axis",
                "own_strict",
                "own_edge",
                "own_vertex",
                "real_pruned",
                "real_kept",
            )
        ),
        "all raw image decisions",
    )
    if periodic:
        need(
            c["own_axis"] == 6 * 69
            and c["own_edge"] == 12 * 69
            and c["own_vertex"] == 8 * 69
            and c["own_strict"] == 316 * 69
            and c["walls"] == 0
            and 0 < c["moving_images"] < c["images"]
            and c["real_kept"] > 0
            and c["real_pruned"] > 0,
            "periodic decisions",
        )
    else:
        need(
            c["walls"] == 6 * 69
            and c["images"] == 69 * 68 == c["real_kept"]
            and c["real_pruned"] == 0,
            "bounded decisions",
        )
    return c


def verified_cases(
    directory,
    originals,
    *,
    schema,
    integration,
    executable,
    arguments,
    memory,
    pilot=None,
    controls=11,
    helpers=(),
    original_certificate=False,
):
    """Check exact build, native tests, deployed inputs, and independent per-case receipts."""
    idx = json.loads((directory / "index.json").read_bytes())
    ref = json.loads((directory / "reference.json").read_bytes())
    original_b = (originals / "index.json").read_bytes()
    old = json.loads(original_b)
    need(
        idx["schema"] == schema
        and ref["source"] == idx["source"]
        and sha(original_b) == idx["original_index"]
        and old["archive_sha256"] == idx["original_archive"],
        "three source generations",
    )
    paths, tests = idx["paths"], idx["test_ids"]
    expected = set(old["cases"])
    need(len(expected) == 108, "108 original literal inputs")
    if pilot is not None:
        calibration = idx["calibration"]
        need(
            calibration == {"key": pilot, **ref["paths"][pilot]}
            and type(calibration["passed"]) is bool,
            "independent calibration and native identity",
        )
        if not calibration["passed"]:
            expected = {pilot}
    need(
        set(paths) == expected == set(ref["paths"]) == set(idx["input_links"])
        and len(tests) == controls
        and set(tests) == set(idx["controls"]),
        "complete registered catalog",
    )
    native = load_archive(directory / "evidence.tar.gz", idx["sha256"], idx["members"])
    refs = load_archive(directory / "reference.tar.gz", ref["sha256"], ref["members"])
    shared = {"reana.yaml", "service.json", "terminal.json", "inputs.json"}
    native_names = shared | {"case.json", "native.json", "stdout.gz", "stderr.txt"}
    ref_names = shared | {"mapping.json", "review.json"}
    build_names = {
        "build.json",
        "runtime.json",
        "snapshot.json",
        "terminal.json",
        "service.json",
        *(f"build-{i}.log" for i in range(4)),
    }
    need(
        set(native)
        == {"build/" + n for n in build_names}
        | {k + "/" + n for k in set(paths) | set(tests) for n in native_names},
        "complete native output inventory",
    )
    need(
        set(refs)
        == {"load.py", "review.py", *helpers}
        | {k + "/" + n for k in paths for n in ref_names},
        "complete independent outputs",
    )
    reference_inputs = load_archive(
        originals / "evidence.tar.gz", old["archive_sha256"]
    )
    base = "build/"
    build = json.loads(native[base + "build.json"])
    terminal = json.loads(native[base + "terminal.json"])
    service = json.loads(native[base + "service.json"])
    source = json.loads(native[base + "snapshot.json"])
    need(
        terminal["id"] == service["uuid"] == idx["parent"]
        and terminal["version"] == 1
        and terminal["status"] == "finished"
        and service["workflow"] == terminal["workflow"],
        "unique original compiler",
    )
    need(
        sha(native[base + "build.json"])
        == service["outputs"]["outputs/kinetic/build.json"]["sha256"]
        and build["source"] == idx["source"] == source["source_revision"]
        and build["runtime"] == sha(native[base + "runtime.json"])
        and len(build["commands"]) == 4,
        "compiler source and runtime",
    )
    for i, c in enumerate(build["commands"]):
        need(
            c["returncode"] == 0 and c["sha256"] == sha(native[f"build/build-{i}.log"]),
            "immutable compiler gate",
        )
    programs = build["programs"]
    need(
        set(programs) == {"moving_mesh", integration, executable}
        and set(idx["controls"].values())
        == {s for v in programs.values() for s in v["selectors"]},
        "original compiled tests",
    )
    need(
        ref["review_sha256"] == sha(refs["review.py"]), "independent arithmetic source"
    )
    if helpers:
        need(
            ref["helpers"] == {name: sha(refs[name]) for name in helpers},
            "complete arithmetic sources",
        )
    seen = {idx["parent"]}
    old_ids = set()
    measured = {}
    for k in sorted(set(tests) | set(paths)):

        def n_data(name, key=k):
            return native[key + "/" + name]

        def r_data(name, key=k):
            return refs[key + "/" + name]

        uid = tests.get(k) if k in tests else paths[k]
        svc, pins = job(native, k, uid, seen, memory)
        case = json.loads(n_data("case.json"))
        local = json.loads(n_data("native.json"))
        name = case["program"]
        program = programs[name]
        z = n_data("stdout.gz")
        raw = gzip.decompress(z)
        need(
            local["case"] == case
            and case["key"] == k
            and case["source"] == case["protocol"] == idx["source"]
            and case["build"] == idx["parent"]
            and case["binary"] == program["sha256"],
            k + " native case",
        )
        need(
            local["returncode"] == 0
            and local["timed_out"] is False
            and local["stdout_sha256"] == sha(raw)
            and local["native_stdout_bytes"] == len(raw),
            k + " original output",
        )
        need(
            set(svc["outputs"]) == {"stdout.part0000", "result.json", "stderr.txt"}
            and sha(n_data("native.json")) == svc["outputs"]["result.json"]["sha256"]
            and sha(n_data("stderr.txt"))
            == svc["outputs"]["stderr.txt"]["sha256"]
            == local["stderr_sha256"]
            and local["parts"]["stdout.part0000"] == svc["outputs"]["stdout.part0000"],
            k + " original acquisition",
        )
        pieces(z, local["parts"])
        need(
            set(pins) == {"case.json", "program.gz", "run.py", "reana.yaml"}
            and pins["run.py"]["sha256"]
            == source["source_sha256"]["reana/m2c_spatial_case.py"]
            == case["runner"]
            and pins["case.json"]["sha256"] == sha(n_data("case.json"))
            and pins["program.gz"]["sha256"] == program["compressed_sha256"],
            k + " immutable deployed instructions",
        )
        if k in tests:
            sel = idx["controls"][k]
            need(
                sel in program["selectors"]
                and case["args"] == ["--exact", sel, "--nocapture", "--test-threads=1"]
                and raw.count(b"running 1 test\n") == 1
                and ("test " + sel + " ... ok\n").encode() in raw
                and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw,
                k + " exact native leaf",
            )
            continue
        origin = old["cases"][k]["workflow"]
        original = reference_inputs[k + "/literal.json"]
        orig_term = json.loads(reference_inputs[k + "/terminal.json"])
        need(
            origin == json.loads(reference_inputs[k + "/result.json"])
            and orig_term["version"] == 1
            and orig_term["status"] == "finished"
            and orig_term["id"] == origin["uuid"]
            and origin["uuid"] not in old_ids,
            k + " independent literal origin",
        )
        old_ids.add(origin["uuid"])
        need(
            idx["input_links"][k]
            == {"literal_sha256": sha(original), "original": origin["uuid"]}
            and origin["outputs"]["literal.json"]["sha256"] == sha(original),
            k + " original trajectory",
        )
        p = json.loads(original)
        need(
            name == executable and case["args"] == arguments(p),
            k + " complete native trajectory",
        )
        rr = ref["paths"][k]
        refsvc, rpins = job(refs, k, rr["uuid"], seen, memory)
        result = json.loads(r_data("review.json"))
        mapping = json.loads(r_data("mapping.json"))
        need(
            rr["native"] == uid
            and type(result["passed"]) is bool
            and result["passed"] is (True if pilot is None else rr["passed"])
            and result["raw_sha256"] == sha(raw)
            and result["literal_sha256"] == sha(original)
            and refsvc["outputs"]
            == {
                "review.json": {
                    "sha256": sha(r_data("review.json")),
                    "bytes": len(r_data("review.json")),
                }
            }
            and rr["review_sha256"] == sha(r_data("review.json")),
            k + " independent numerical verdict",
        )
        need(
            len(z) == mapping["bytes"]
            and sha(z) == mapping["sha256"]
            and rpins["mapping.json"]["sha256"] == sha(r_data("mapping.json"))
            and rpins["literal.json"]["sha256"] == sha(original)
            and rpins["review.py"]["sha256"] == ref["review_sha256"]
            and rpins["load.py"]["sha256"] == sha(refs["load.py"]),
            k + " two independent inputs",
        )
        supplemental = set(helpers)
        for name in helpers:
            need(
                rpins[name] == {"bytes": len(refs[name]), "sha256": sha(refs[name])},
                k + " arithmetic source",
            )
        if original_certificate:
            cert = reference_inputs[k + "/certificate.json"]
            pin = {"bytes": len(cert), "sha256": sha(cert)}
            need(
                origin["outputs"]["certificate.json"]
                == rpins["certificate.json"]
                == pin
                and result["certificate_sha256"] == pin["sha256"],
                k + " original root and occlusion certificate",
            )
            supplemental.add("certificate.json")
        parts = mapping["parts"]
        need(
            parts == [f"raw.part{i:04d}" for i in range((len(z) + 649999) // 650000)]
            and set(rpins)
            == set(parts)
            | {"mapping.json", "literal.json", "review.py", "load.py", "reana.yaml"}
            | supplemental,
            k + " reducer input set",
        )
        for i, part in enumerate(parts):
            b = z[650000 * i : 650000 * (i + 1)]
            need(
                rpins[part] == {"bytes": len(b), "sha256": sha(b)},
                k + " original uploaded output",
            )
        measured[k] = (p, result)
    need(
        len(seen) == 1 + len(tests) + 2 * len(paths)
        and len(old_ids) == len(paths)
        and not seen & old_ids,
        "distinct native and reference identities",
    )
    return idx, ref, measured, len(seen)


def verify(directory, originals):
    idx, ref, measured, workflows = verified_cases(
        directory,
        originals,
        schema="m2c-kinetic-planes-packet-v1",
        integration="kinetic_planes3",
        executable="kinetic-planes3",
        arguments=args_for,
        memory="2Gi",
    )
    groups = defaultdict(dict)
    totals = {False: Counter(), True: Counter()}
    for p, result in measured.values():
        periodic = p["periodic"]
        counts = inventory_counts(result["counts"], periodic)
        totals[periodic].update(counts)
        group = (periodic, p["epsilon_exponent"], p["centre_shift_1024"])
        perm = tuple(p["permutation"])
        need(perm not in groups[group], "repeated permutation")
        groups[group][perm] = counts
    need(
        set(groups) == set(product([False, True], [9, 16, 28], [-1, 0, 1]))
        and workflows == 228,
        "108 new native paths and independent comparisons",
    )
    for group, rows in groups.items():
        need(
            set(rows) == set(permutations(range(3)))
            and all(v == rows[(0, 1, 2)] for v in rows.values()),
            f"axis permutations {group}",
        )
    return {
        "schema": "m2c-complete-plane-inventory-v1",
        "passed": True,
        "source": idx["source"],
        "reference": ref["revision"],
        "paths": len(measured),
        "controls": len(idx["test_ids"]),
        "original_workflows": workflows,
        "permutation_groups": len(groups),
        "bounded": dict(totals[False]),
        "periodic": dict(totals[True]),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("native", type=Path)
    p.add_argument("originals", type=Path)
    p.add_argument("summary", type=Path)
    args = p.parse_args()
    args.summary.write_text(
        json.dumps(
            verify(args.native, args.originals),
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )
