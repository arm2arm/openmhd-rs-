"""Compare accepted magnetic transfers against independently integrated RK4 magnetic powers."""

import argparse
import gzip
import io
import json
import math
import sys
import tarfile
from collections import defaultdict
from itertools import product
from pathlib import Path

from review_m2c_smooth_step import END, cell_oracle, require, sha

SUM = math.fsum
HEUN = (8, 16, 32, 64, 128)
RK4 = (128, 256, 512)
CHANNELS = ("geometry", "raw", "projection")
IDS = tuple(range(64))


def contents(blob):
    entries = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r|gz") as ar:
        for m in ar:
            require(
                m.isfile() and m.name not in entries, "regular unique evidence file"
            )
            entries[m.name] = ar.extractfile(m).read()
    return entries


def exact_int(x):
    require(x == int(x), "non-integral case identity")
    return int(x)


def put(table, group, key, value):
    require(key not in table[group], "duplicate cell")
    table[group][key] = value


def state(words):
    v, *rest = words
    q = tuple(rest[:5])
    b = tuple(rest[5:8])
    p = rest[8]
    require(len(rest) == 9 and v > 0 and q[0] > 0 and p > 0, "positive state")
    eb = 0.5 * v * SUM(a * a for a in b)
    kin = SUM(a * a for a in q[1:4]) / (2 * q[0])
    thermal = v * p / (5 / 3 - 1)
    return v, q, b, p, eb, kin, thermal


def diagnostics(rows, mean, scale, baseline, scales, metrics):
    require(set(rows) == set(IDS), "all persistent cells")
    ordered = [rows[i] for i in IDS]
    volume = SUM(r[0] for r in ordered)
    metrics["min_pressure"] = min(metrics["min_pressure"], *(r[3] for r in ordered))
    metrics["min_density"] = min(
        metrics["min_density"], *(r[1][0] / r[0] for r in ordered)
    )
    metrics["mean"] = max(
        metrics["mean"],
        *(
            abs(SUM(r[0] * r[2][k] for r in ordered) / volume - mean) / scale
            for k in range(3)
        ),
    )
    metrics["gas_budget"] = max(
        metrics["gas_budget"],
        *(
            abs(SUM(r[1][k] for r in ordered) - baseline[k]) / scales[k]
            for k in range(5)
        ),
    )
    metrics["volume"] = max(metrics["volume"], abs(volume - 1))
    metrics["thermal_equation"] = max(
        metrics["thermal_equation"],
        *(abs(r[1][4] - r[5] - r[4] - r[6]) / scales[4] for r in ordered),
    )


def trajectory(raw, case):
    field, _, ns, _, _, _, _, method = case["args"]
    steps = int(ns)
    states, cell, refbins = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    stages = {}
    for line in raw.splitlines():
        tag, *words = line.split()
        a = list(map(float, words))
        require(all(map(math.isfinite, a)), "finite output words")
        if tag == b"ENERGY_STATE":
            require(len(a) == 13 and a[1] == a[0] * END / 4, "state time")
            put(states, exact_int(a[0]), exact_int(a[2]), state(a[3:]))
        elif tag == b"ENERGY_CELL":
            require(method == "heun" and len(a) == 16, "Heun cell schema")
            put(
                cell,
                (exact_int(a[0]), exact_int(a[1])),
                exact_int(a[2]),
                (state(a[3:13]), a[13:]),
            )
        elif tag == b"ENERGY_STAGE":
            require(
                method == "heun" and len(a) == 10 and a[2] == a[0] * END / steps,
                "Heun stage time",
            )
            k = exact_int(a[0]), exact_int(a[1])
            require(k not in stages, "duplicate Heun stage")
            stages[k] = a[3:]
        elif tag == b"ENERGY_RK4_STAGE":
            require(
                method == "rk4-gcl" and len(a) == 6 and a[1] == a[0] * END / steps,
                "RK4 stage time",
            )
            k = exact_int(a[0])
            require(k not in stages, "duplicate RK4 stage")
            stages[k] = a[2:]
        elif tag == b"ENERGY_BIN":
            require(method == "rk4-gcl" and len(a) == 5, "RK4 transfers")
            put(refbins, exact_int(a[0]), exact_int(a[1]), a[2:])
        else:
            raise ValueError("unknown energy record")
    require(
        set(states) == set(range(5))
        and all(set(v) == set(IDS) for v in states.values()),
        "five full states",
    )
    initial = states[0]
    for i, r in initial.items():
        ref = cell_oracle(case["args"][:6], 4, i, 0.0)
        require(
            abs(ref["volume"] - r[0]) < 3e-14
            and max(abs(x - y) for x, y in zip(ref["q"], r[1])) < 3e-14,
            "independent initial volumes and integrated gas",
        )
    baseline = [SUM(r[1][k] for r in initial.values()) for k in range(5)]
    eb0 = SUM(r[4] for r in initial.values())
    require(eb0 > 0, "nonzero discrete field energy")
    momentum_scale = math.sqrt(2 * baseline[0] * baseline[4])
    scales = [baseline[0], *[momentum_scale] * 3, baseline[4]]
    guide = 0.5 if field == "low-beta" else 0.0
    mean = guide / math.sqrt(3)
    field_scale = guide + 0.05
    metrics = dict.fromkeys(
        (
            "thermal_equation",
            "local_s21",
            "local_s22",
            "gas_budget",
            "volume",
            "mean",
            "solve",
            "gcl",
        ),
        0.0,
    )
    metrics.update(min_pressure=math.inf, min_density=math.inf)

    def measure(rows):
        diagnostics(rows, mean, field_scale, baseline, scales, metrics)

    for rows in states.values():
        measure(rows)
    signed = [[[] for _ in CHANNELS] for _ in range(2)]
    absolute = [[[] for _ in CHANNELS] for _ in range(2)]
    if method == "heun":
        expected = set(product(range(1, steps + 1), range(2)))
        require(
            set(stages) == expected == set(cell), "every predictor and corrected state"
        )
        previous = initial
        entries = defaultdict(list)
        for j in range(1, steps + 1):
            bin_id = (j - 1) // (steps // 4) + 1
            for stage in range(2):
                values = cell[j, stage]
                report = stages[j, stage]
                current = {i: r[0] for i, r in values.items()}
                measure(current)
                require(
                    report[2] == min(v[1][0] / v[0] for v in current.values())
                    and report[3] == min(v[3] for v in current.values()),
                    "reported stage pressure and density",
                )
                metrics["solve"] = max(metrics["solve"], report[0])
                metrics["gcl"] = max(metrics["gcl"], report[1])
                stats = [[0.0, 0.0] for _ in CHANNELS]
                for i in IDS:
                    old = previous[i]
                    new, v = values[i]
                    s21 = new[4] - old[4] - SUM(v)
                    s22 = (new[6] - old[6]) - (
                        (new[1][4] - old[1][4]) - (new[5] - old[5]) - SUM(v)
                    )
                    metrics["local_s21"] = max(metrics["local_s21"], abs(s21) / eb0)
                    metrics["local_s22"] = max(
                        metrics["local_s22"], abs(s22) / scales[4]
                    )
                    for k, x in enumerate(v):
                        stats[k][0] += x
                        stats[k][1] += abs(x)
                        if stage == 1:
                            entries[bin_id, i, k].append(x)
                for k, (a, b) in enumerate(stats):
                    signed[stage][k].append(a)
                    absolute[stage][k].append(b)
            previous = current
            if j % (steps // 4) == 0:
                require(
                    previous == states[bin_id],
                    "corrector equals published bin endpoint",
                )
        integrals = {key: SUM(v) for key, v in entries.items()}
    else:
        require(
            set(stages) == set(range(1, steps + 1))
            and set(refbins) == set(range(1, 5))
            and all(set(v) == set(IDS) for v in refbins.values()),
            "reference stages and closed bins",
        )
        metrics["solve"] = max(abs(z) for r in stages.values() for z in r)
        integrals = {
            (b, i, k): refbins[b][i][k]
            for b, i, k in product(range(1, 5), IDS, range(3))
        }
        for b, i in product(range(1, 5), IDS):
            old, new = states[b - 1][i], states[b][i]
            change = SUM(refbins[b][i])
            metrics["local_s21"] = max(
                metrics["local_s21"], abs(new[4] - old[4] - change) / eb0
            )
            metrics["local_s22"] = max(
                metrics["local_s22"],
                abs(
                    (new[6] - old[6])
                    - ((new[1][4] - old[1][4]) - (new[5] - old[5]) - change)
                )
                / scales[4],
            )
    require(len(integrals) == 4 * 64 * 3, "four matched per-owner energy bins")
    summary = {"metrics": metrics}
    if method == "heun":
        summary["signed_by_stage"] = [[SUM(v) for v in row] for row in signed]
        summary["sum_absolute_by_stage"] = [[SUM(v) for v in row] for row in absolute]
    return eb0, integrals, summary


def difference(x, y, k, eb0):
    v = [(x[b, i, k] - y[b, i, k]) / eb0 for b, i in product(range(1, 5), IDS)]
    return {"absolute_signed": abs(SUM(v)), "sum_absolute": SUM(map(abs, v))}


def verify_build(controls, source, parent):
    inventory = json.loads((controls / "results.json").read_bytes())
    control_blob = (controls / "controls.tar.gz").read_bytes()
    require(
        sha(control_blob) == inventory["archive_sha256"]
        and source == inventory["source"]
        and parent == inventory["parent"]
        and inventory["passed"] == 26
        and inventory["original_workflows"] == 27,
        "native prerequisites",
    )
    compiled = contents(control_blob)
    require(
        {k: sha(v) for k, v in compiled.items()} == inventory["members"],
        "native prerequisite membership",
    )
    build = json.loads(compiled["build/build.json"])
    snapshot = json.loads(compiled["build/snapshot.json"])
    bt = json.loads(compiled["build/terminal.json"])
    bp = json.loads(compiled["build/service.json"])
    require(
        bt["version"] == 1
        and bt["status"] == "finished"
        and bt["id"] == bp["uuid"] == parent
        and build["source"] == snapshot["source_revision"] == source
        and build["runtime"] == sha(compiled["build/runtime.json"])
        and bp["outputs"]["outputs/smooth/build.json"]["sha256"]
        == sha(compiled["build/build.json"])
        and bp["outputs"]["outputs/runtime.json"]["sha256"] == build["runtime"]
        and len(build["commands"]) == 4
        and all(
            c["returncode"] == 0
            and c["sha256"] == sha(compiled[f"build/build-{i}.log"])
            for i, c in enumerate(build["commands"])
        ),
        "original compiler",
    )
    verified_tests = set()
    test_uuids = {parent}
    for item in json.loads(compiled["selections.json"]):
        key = item["key"]
        sel = item["selector"]

        def selected(n, prefix=key):
            return compiled[prefix + "/" + n]

        term, svc, inputs, native = [
            json.loads(selected(n))
            for n in ("terminal.json", "service.json", "inputs.json", "native.json")
        ]
        raw = gzip.decompress(selected("stdout.gz"))
        testprog = build["programs"][item["program"]]
        require(
            term["id"] == item["uuid"] == svc["uuid"] == inputs["uuid"]
            and term["id"] not in test_uuids
            and term["version"] == 1
            and term["status"] == "finished"
            and svc["spec"] == sha(selected("reana.yaml"))
            and svc["inputs"] == sha(selected("inputs.json")),
            key + " native control provenance",
        )
        require(
            svc["outputs"]["result.json"]["sha256"] == sha(selected("native.json"))
            and native["returncode"] == 0
            and not native["timed_out"]
            and native["stdout_sha256"] == item["raw_sha256"] == sha(raw)
            and sel in testprog["selectors"]
            and native["case"]["args"]
            == ["--exact", sel, "--nocapture", "--test-threads=1"]
            and native["case"]["source"] == native["case"]["protocol"] == source
            and native["case"]["build"] == parent
            and native["case"]["binary"] == testprog["sha256"]
            and inputs["files"]["program.gz"]["sha256"] == testprog["compressed_sha256"]
            and raw.count(b"running 1 test\n") == 1
            and ("test " + sel + " ... ").encode() in raw
            and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw,
            key + " exact native test",
        )
        test_uuids.add(term["id"])
        verified_tests.add(sel)
    require(
        len(test_uuids) == 27
        and verified_tests
        == {sel for prog in build["programs"].values() for sel in prog["selectors"]},
        "complete original source suite",
    )
    return {
        "source": source,
        "parent": parent,
        "program": build["programs"]["m2c-smooth-step"],
        "lock": build["lock"],
        "vendor": build["vendor"],
        "source_files": snapshot["source_sha256"],
        "snapshot_digest": sha(compiled["build/snapshot.json"]),
        "input_digest": bp["inputs"],
        "executions": test_uuids,
    }


def verify_recorder_revision(data, original, revision):
    path = "crates/mhd-vector-pot/examples/m2c_smooth/partition.rs"
    old = data["recorders/heun.rs"]
    new = data["recorders/reference.rs"]
    first = b"if method == Method::Rk4 {"
    second = b"if matches!(method, Method::Rk4 | Method::Rk4Gcl) {"
    require(
        original["source"] == "a83f25dfb309a6127a07649204ac75a1cb9f4e87"
        and revision["source"] == "94ad79972ca069532c8e21629fb29e1b63ff364c"
        and old.count(first) == 1
        and old.replace(first, second) == new
        and original["lock"] == revision["lock"]
        and original["vendor"] == revision["vendor"]
        and not original["executions"] & revision["executions"],
        "original and repaired compilers",
    )

    def compiled_files(p):
        return {
            k: v
            for k, v in p["source_files"].items()
            if k.startswith(("crates/", "apps/", "reana/", "docs/galaxy/fixtures/"))
            or k in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml")
        }

    files = compiled_files(original)
    require(files[path] == sha(old), "original writer in the compiled snapshot")
    files[path] = sha(new)
    require(
        files == compiled_files(revision),
        "one writer condition across both compiled applications",
    )
    for label, p in (("heun", original), ("reference", revision)):
        body = data["recorders/" + label + "-build-inputs.json"]
        inputs = json.loads(body)
        require(
            sha(body) == p["input_digest"]
            and inputs["uuid"] == p["parent"]
            and inputs["files"]["snapshot.json"]["sha256"] == p["snapshot_digest"],
            "snapshot downloaded from its unique original build",
        )


def check_output_prerequisite(data, proof):
    gate = json.loads(data["output-control/receipt.json"])
    raw = data["output-control/summary.json"]
    findings = json.loads(raw)
    inputs = data["output-control/inputs.json"]
    staged = json.loads(inputs)
    receipt = gate["reduction"]
    terminal = gate["terminal"]
    require(
        gate["source"] == proof["source"]
        and gate["checker"]
        == proof["source_files"]["scripts/check_m2c_partition_output.py"]
        and gate["summary"] == findings
        and gate["summary_sha256"] == sha(raw)
        and receipt["outputs"]["summary.json"]["sha256"] == sha(raw)
        and terminal["id"] == staged["uuid"] == receipt["uuid"]
        and terminal["status"] == "finished"
        and terminal["version"] == 1
        and terminal["workflow"] == receipt["workflow"]
        and terminal["id"] not in proof["executions"]
        and receipt["inputs"] == sha(inputs)
        and staged["files"]["check.py"]["sha256"] == gate["checker"]
        and findings["passed"] is True
        and findings["original_rejection"] == "incomplete cell transfer bins"
        and [
            findings[k] for k in ("owners", "bins", "states", "stages", "transfer_rows")
        ]
        == [64, 4, 320, 128, 256],
        "actual fixed-mesh recorder prerequisite",
    )
    origins = gate["origins"]
    require(
        set(origins) == {"original", "legacy", "balanced"}
        and len({v["terminal"]["id"] for v in origins.values()}) == 3,
        "three output control identities",
    )
    for mode, row in origins.items():
        acquisition = row["acquisition"]
        require(
            row["terminal"]["id"] == acquisition["uuid"]
            and row["terminal"]["status"] == "finished"
            and row["terminal"]["version"] == 1
            and acquisition["result"] == row["native_sha256"]
            and findings["compressed_inputs"][mode]
            == acquisition["compressed_sha256"]
            == staged["files"][mode + ".gz"]["sha256"],
            "control input " + mode,
        )
        if mode != "original":
            require(
                acquisition["parent"] == proof["parent"]
                and acquisition["raw_sha256"] == findings["common_stdout_sha256"],
                "matching fixed reference " + mode,
            )
    return gate


def verify(packet, controls):
    data = contents(packet.read_bytes())
    idx = json.loads(data.pop("index.json"))
    require(
        {k: sha(v) for k, v in data.items()} == idx["members"],
        "all archived case members",
    )
    reference = verify_build(controls, idx["source"], idx["build"])
    original = reference
    gate = None
    if "heun_source" in idx:
        original = verify_build(
            controls / "heun", idx["heun_source"], idx["heun_build"]
        )
        verify_recorder_revision(data, original, reference)
        gate = check_output_prerequisite(data, reference)
        require(
            gate["origins"]["original"]["acquisition"]["parent"] == original["parent"],
            "original incomplete control source",
        )
    test_uuids = original["executions"] | reference["executions"]
    field, motion = idx["field"], idx["motion"]
    require(
        field in ("advection", "low-beta")
        and motion in ("fixed", "comoving", "deforming"),
        "registered configuration",
    )
    expected = {
        (method, n) for method, ns in (("heun", HEUN), ("rk4-gcl", RK4)) for n in ns
    }
    seen = set()
    powers = {}
    runs = {}
    initial = None
    for method, n in sorted(expected):
        proof = original if method == "heun" else reference
        program = proof["program"]
        k = f"{field}-{motion}-{method}-{n}"

        def b(name, key=k):
            return data[key + "/" + name]

        case, svc, term, inputs, plan, native = [
            json.loads(b(name))
            for name in (
                "case.json",
                "service.json",
                "terminal.json",
                "inputs.json",
                "plan.json",
                "native.json",
            )
        ]
        uid = term["id"]
        z = b("stdout.gz")
        raw = gzip.decompress(z)
        require(
            idx["steps"][k] == uid == svc["uuid"] == inputs["uuid"]
            and uid not in seen
            and uid != proof["parent"]
            and term["version"] == 1
            and term["status"] == "finished"
            and term["workflow"] == svc["workflow"],
            k + " original terminal",
        )
        seen.add(uid)
        require(
            plan["case"] == case == native["case"]
            and case["program"] == "m2c-smooth-step"
            and case["source"] == case["protocol"] == proof["source"]
            and case["binary"] == program["sha256"]
            and case["build"] == proof["parent"]
            and case["args"]
            == [field, motion, str(n), "0", "4", "2", "--partition", method],
            k + " original calculation",
        )
        pins = inputs["files"]
        spec = b("reana.yaml")
        steps = json.loads(spec)["workflow"]["specification"]["steps"]
        require(
            sha(spec) == svc["spec"] == pins["reana.yaml"]["sha256"]
            and sha(b("inputs.json")) == svc["inputs"]
            and pins["program.gz"]["sha256"] == program["compressed_sha256"]
            and pins["run.py"]["sha256"]
            == case["runner"]
            == proof["source_files"]["reana/m2c_spatial_case.py"]
            and pins["case.json"]["sha256"] == sha(b("case.json"))
            and len(steps) == 1
            and steps[0]["kubernetes_cpu_limit"]
            == steps[0]["kubernetes_cpu_request"]
            == "2"
            and steps[0]["kubernetes_memory_limit"] == "8Gi",
            "staged inputs and per-case resources",
        )
        require(
            native["returncode"] == 0
            and not native["timed_out"]
            and native["stdout_sha256"] == sha(raw)
            and native["native_stdout_bytes"] == len(raw)
            and native["stderr_sha256"]
            == sha(b("stderr.txt"))
            == svc["outputs"]["stderr.txt"]["sha256"]
            and sha(b("native.json")) == svc["outputs"]["result.json"]["sha256"],
            k + " original output",
        )
        parts = native["parts"]
        pos = 0
        require(
            parts
            and sorted(parts) == [f"stdout.part{i:04d}" for i in range(len(parts))],
            k + " original parts",
        )
        for part in sorted(parts):
            size = parts[part]["bytes"]
            require(
                sha(z[pos : pos + size]) == parts[part]["sha256"],
                k + " complete stdout piece",
            )
            pos += size
        require(pos == len(z), k + " complete original stdout")
        if gate and (field, motion, method, n) == (
            "advection",
            "fixed",
            "rk4-gcl",
            128,
        ):
            calibration = gate["origins"]["balanced"]["acquisition"]
            require(
                calibration["uuid"] == uid and calibration["raw_sha256"] == sha(raw),
                "same pilot within the scientific cadence",
            )
        e, transfers, run = trajectory(raw, case)
        if initial is None:
            initial = e
        require(initial == e, "same discrete initial magnetic energy")
        powers[method, n] = transfers
        runs[f"{method}-{n}"] = run
    require(
        len(seen) == len(idx["steps"]) == 8 and not seen & test_uuids,
        "eight distinct native workflows",
    )
    channels = {}
    for k, name in enumerate(CHANNELS):
        uncertainty = max(
            difference(powers["rk4-gcl", a], powers["rk4-gcl", b], k, initial)[
                "sum_absolute"
            ]
            for a, b in ((128, 256), (256, 512))
        )
        errs = [
            difference(powers["heun", n], powers["rk4-gcl", 512], k, initial)
            for n in HEUN
        ]
        l1 = [e["sum_absolute"] for e in errs]
        zero = k == 0 and motion in ("fixed", "comoving")
        shape = (
            max(l1) <= 256 * sys.float_info.epsilon
            if zero
            else all(l1[i + 1] < a for i, a in enumerate(l1[:-1]))
        )
        channels[name] = {
            "rk4_uncertainty": uncertainty,
            "heun_errors": errs,
            "geometric_zero": zero,
            "passes_trend": shape,
            "passed": shape and uncertainty <= 1e-5 and max(errs[-1].values()) <= 1e-3,
        }
    limits = {
        "gas_budget": 1e-10,
        "local_s21": 1e-10,
        "local_s22": 1e-10,
        "thermal_equation": 1e-10,
        "volume": 1e-10,
        "mean": 1e-9,
        "solve": 1e-9,
        "gcl": 1e-12,
    }
    maximum = {key: max(r["metrics"][key] for r in runs.values()) for key in limits}
    passing = all(maximum[k] <= bound for k, bound in limits.items()) and all(
        x["passed"] for x in channels.values()
    )
    return {
        "schema": "m2c-cellwise-energy-comparison-v3"
        if gate
        else "m2c-cellwise-energy-comparison-v2",
        **(
            {
                "heun_source": original["source"],
                "heun_build": original["parent"],
                "reference_build": reference["parent"],
                "output_control": gate["terminal"]["id"],
            }
            if gate
            else {}
        ),
        "source": idx["source"],
        "field": field,
        "motion": motion,
        "passed": passing,
        "controls": 52 if gate else 26,
        "originals": idx["steps"],
        "heun_steps": HEUN,
        "rk4_steps": RK4,
        "bins": 4,
        "owners": 64,
        "initial_discrete_magnetic_energy": initial,
        "channels": channels,
        "maxima": maximum,
        "runs": runs,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("controls", type=Path)
    p.add_argument("summary", type=Path)
    a = p.parse_args()
    a.summary.write_text(
        json.dumps(
            verify(a.packet, a.controls), indent=2, sort_keys=True, allow_nan=False
        )
        + "\n"
    )
