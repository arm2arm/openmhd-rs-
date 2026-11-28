"""Check the original workflows and replay the published 3D checkpoint comparisons offline."""
import argparse
import gzip
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

# Field, motion, total steps, boost index, planes, checkpoint step, three thread counts.
CASES = {
    "helix": ("advection", "deforming", 16, 0, 4, 7, [2, 1, 2]),
    "wave": ("alfven", "deforming", 64, 2, 3, 33, [1, 2, 1]),
    "low-beta": ("low-beta", "deforming", 16, 1, 4, 11, [2, 2, 1]),
    "uniform": ("uniform", "comoving", 16, 0, 3, 5, [1, 1, 2]),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_hash(data, record, name):
    require({"bytes": len(data), "sha256": sha(data)} == record, name)


def workflow(files, prefix, cpu, memory):
    def get(name):
        return files[f"{prefix}/{name}"]
    service = json.loads(get("service.json"))
    terminal = json.loads(get("terminal.json"))
    inputs = json.loads(get("inputs.json"))
    require(service["uuid"] == inputs["uuid"] == terminal["id"] and
            terminal["version"] == 1 and terminal["status"] == "finished" and
            terminal["workflow"] == service["workflow"], prefix + " terminal")
    spec = get("reana.yaml")
    require(service["inputs"] == sha(get("inputs.json")) and service["spec"] == sha(spec), prefix + " spec")
    for name, record in service["outputs"].items():
        check_hash(get("outputs/" + name), record, prefix + " output " + name)
    step, = json.loads(spec)["workflow"]["specification"]["steps"]
    require(step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == str(cpu)
            and step["kubernetes_memory_limit"] == memory, prefix + " resources")
    return service["uuid"], inputs["files"], get


def inventory(raw, planes, start, stop, initial, final):
    rows = [line.split() for line in raw.splitlines()]
    n = planes ** 3
    expected = Counter({b"INITIAL": n if initial else 0, b"STAGE": 2*(stop-start),
                        b"CELL_LEDGER": 2*n if final else 0, b"FINAL": n if final else 0,
                        b"GAUGE": 1 if final else 0})
    require(Counter(row[0] for row in rows) == +expected, "trajectory row counts")
    def integer(word):
        value = float(word)
        require(value.is_integer(), "integer output index")
        return int(value)
    require([(integer(row[1]), integer(row[2])) for row in rows if row[0] == b"STAGE"] ==
            [(k, stage) for k in range(start, stop) for stage in (0, 1)], "both ordered Heun stages")
    for name, present in [(b"INITIAL", initial), (b"FINAL", final)]:
        require([integer(row[1]) for row in rows if row[0] == name] == (list(range(n)) if present else []),
                "persistent cell inventory")
    require([(integer(row[1]), integer(row[2])) for row in rows if row[0] == b"CELL_LEDGER"] ==
            ([(stage, k) for stage in (0, 1) for k in range(n)] if final else []), "both per-cell ledgers")


def check_replay(key, c, get, result):
    field, motion, steps, boost, planes, cut, threads = CASES[key]
    args = [field, motion, str(steps), str(boost), str(planes)]
    require(c["args"] == args and c["cut"] == cut and c["threads"] == threads, key + " registered case")
    stdout = {}
    for name, count in zip(("full", "prefix", "resume", "mismatch"), threads + threads[2:]):
        command = result["commands"][name]
        expected = [*args, str(count)]
        if name != "full":
            expected += ["--save-after" if name == "prefix" else "--resume-after", str(cut), "checkpoint.bin"]
        if name == "mismatch":
            expected[0] = "uniform" if field != "uniform" else "advection"
        raw = gzip.decompress(get("outputs/" + name + ".stdout.gz"))
        stderr = get("outputs/" + name + ".stderr")
        require(command["argv"] == expected and len(raw) == command["bytes"] and
                sha(raw) == command["stdout"] and sha(stderr) == command["stderr"], key + " " + name)
        if name == "mismatch":
            require(command["returncode"] not in (None, 0) and not raw and
                    b"checkpoint does not match the requested benchmark and step" in stderr, key + " wrong case")
        else:
            require(command["returncode"] == 0 and not stderr, key + " exit")
        stdout[name] = raw
    inventory(stdout["full"], planes, 0, steps, True, True)
    inventory(stdout["prefix"], planes, 0, cut, True, False)
    inventory(stdout["resume"], planes, cut, steps, False, True)
    require(stdout["full"] == stdout["prefix"] + stdout["resume"], key + " complete native transcript")
    checkpoint = get("outputs/checkpoint.bin")
    require(checkpoint and result["checkpoint_present"] is True and
            sha(checkpoint) == result["checkpoint_sha256"] and result["passed"] is True, key + " checkpoint")
    return {"cells": planes**3, "steps": steps, "split": cut, "threads": threads,
            "checkpoint_bytes": len(checkpoint), "checkpoint_sha256": sha(checkpoint),
            "transcript_bytes": len(stdout["full"]), "transcript_sha256": sha(stdout["full"])}


def check_packet(path):
    files = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            require(member.isfile() and member.name not in files, "duplicate or irregular archive entry")
            files[member.name] = archive.extractfile(member).read()
    outcomes = json.loads(files["outcomes.json"])
    parent, inputs, get = workflow(files, "build", 4, "8Gi")
    snapshot = get("snapshot.json")
    check_hash(snapshot, inputs["snapshot.json"], "compiled snapshot")
    snapshot = json.loads(snapshot)
    source = snapshot["source_revision"]
    meta = json.loads(get("outputs/outputs/smooth/build.json"))
    require(meta["source"] == source == outcomes["source"] and not outcomes["errors"] and
            parent == outcomes["build"], "source and completed output identity")
    for i, cmd in enumerate(meta["commands"]):
        require(cmd["returncode"] == 0 and cmd["sha256"] == sha(get(f"outputs/outputs/smooth/build-{i}.log")), "build log")
    require(len(meta["commands"]) == 4, "four build commands")
    programs = meta["programs"]
    for prog, p in programs.items():
        binary = get(f"outputs/outputs/smooth/{prog}.gz")
        raw = gzip.decompress(binary)
        require(sha(binary) == p["compressed_sha256"] and len(raw) == p["bytes"] and
                sha(raw) == p["sha256"], "native executable " + prog)
    catalog = {(prog, s) for prog, p in programs.items() for s in p["selectors"]}
    controls, replays, seen = {}, {}, {parent}
    for row in outcomes["outcomes"]:
        key = row["key"]
        test = "selector" in row
        uuid, inputs, get = workflow(files, ("tests/" if test else "replays/") + key, 1 if test else 2, "2Gi" if test else "4Gi")
        require(uuid == row["workflow"] and uuid not in seen, key + " original UUID")
        seen.add(uuid)
        raw = get("outputs/result.json")
        require(sha(raw) == row["result"], key + " original result")
        result, case = json.loads(raw), json.loads(get("case.json"))
        require(result["case"] == case and case["source"] == source and case["key"] == key and
                case["build"] == parent, key + " source and parent")
        prog = case["program"] if test else "m2c-smooth-step"
        wrapper = "reana/m2c_spatial_case.py" if test else "reana/m2c_restart_case.py"
        for filename in ("case.json", "run.py"):
            check_hash(get(filename), inputs[filename], key + " " + filename)
        require(case["runner"] == sha(get("run.py")) == snapshot["source_sha256"][wrapper] and
                case["binary"] == programs[prog]["sha256"] and
                inputs["program.gz"]["sha256"] == programs[prog]["compressed_sha256"], key + " frozen executable and runner")
        if test:
            s = row["selector"]
            require(case["args"] == ["--exact", s, "--nocapture", "--test-threads=1"] and s not in controls, key + " selector")
            chunks = []
            for i, name in enumerate(sorted(result["parts"])):
                part = get("outputs/" + name)
                require(name == f"stdout.part{i:04d}", key + " parts")
                check_hash(part, result["parts"][name], key + " " + name)
                chunks.append(part)
            output = gzip.decompress(b"".join(chunks))
            require(result["returncode"] == 0 and result["timed_out"] is False and not get("outputs/stderr.txt")
                    and sha(output) == result["stdout_sha256"] and len(output) == result["native_stdout_bytes"]
                    and b"running 1 test\n" in output and ("test "+s+" ... ok\n").encode() in output and
                    b"1 passed; 0 failed; 0 ignored;" in output, key + " libtest output")
            controls[s] = {"program": prog, "workflow": uuid}
        else:
            require(key in CASES and key not in replays, "registered replay")
            replays[key] = {**check_replay(key, case, get, result), "workflow": uuid}
    require(set(replays) == set(CASES) and len(controls) == 15 and
            {(v["program"], s) for s, v in controls.items()} == catalog, "complete restart catalog")
    return {"source": source, "build": parent, "archive_sha256": sha(path.read_bytes()),
            "member_count": len(files), "controls": controls, "replays": replays}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(check_packet(args.archive), indent=2, sort_keys=True, allow_nan=False)+"\n")
