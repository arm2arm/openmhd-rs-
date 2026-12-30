"""Reconcile each REANA receipt against its inputs, the registered clocks and the trace."""
import gzip
import json

from case import NATIVE, SMALL, read_trace
from packet import require, digest
from stage import HERE, OLD, KEYS, LATE, RESTARTS, EPOCHS, archived, encode, ids
from positions import extract

IMAGE = json.loads((OLD/"late/provenance.json").read_bytes())["runs"]["eps020-coarse"]["image_sha256"]


def load(file):
    return json.loads((HERE/file).read_bytes())


def check(job, args, inputs, workers, memory):
    lines = job["receipt"].splitlines()
    out = digest(job["progress"].encode())
    require(job["inputs"] == inputs and job["args"] == args and job["image_sha256"] == IMAGE
            and job["cpu"] == job["threads"] == workers and job["memory"] == memory
            and job["name"].endswith(".1") and job["output_sha256"] == out
            and all(h + "  " + f in lines for f, h in inputs.items())
            and lines[-2:] == ["status 0", out+"  progress"], job["name"] + " receipt")


def preflight():
    receipt = load("controls.json")
    groups = receipt["controls"]
    require(receipt["source"].startswith("56b433be8")
            and {k: len(v) for k, v in groups.items()} == {"cosmology": 5, "cosmology-box": 6},
            "test groups")
    names = set()
    for jobs in groups.values():
        require(len({j["inputs"]["solver"] for j in jobs.values()}) == 1, "harness")
        for job in jobs.values():
            method = job["args"][4]
            check(job, ["timeout", "240", "./solver", "--exact", method, "--nocapture"],
                  {"solver": job["inputs"]["solver"]}, 1, "2Gi")
            require("test " + method + " ... ok" in job["progress"]
                    and "test result: ok. 1 passed; 0 failed" in job["progress"], method)
            names.add(method)
    require(len(names) == 11, "repeated test")
    return receipt["binary"]


def check_plan(key, plan):
    group, clock = key.split("-")
    control = archived("late", clock)
    command = control["command"]
    command[8:8] = ["--trace-ids", ",".join(map(str, ids()))]
    if key in LATE:
        initial = control["initial"]
        expected = control["files"]
        require([plan["start"], plan["end"]] == control["epochs"], "late endpoints")
    else:
        epoch = int(group[1])
        source = clock if key in RESTARTS else "coarse"
        initial = archived("full", source)["files"][f"particles-{epoch:04}.csv"]
        expected = {"particles-0000.csv": initial, "configuration.txt": control["files"]["configuration.txt"]}
        require(plan["start"] == EPOCHS[epoch-1], "snapshot epoch")
        command[-4] = str(plan["start"])
    require(plan["key"] == key and plan["initial"] == initial and plan["command"] == command
            and plan["selected"] == ids() and plan["originals"] == expected
            and bool(plan["clock"]) == (key in RESTARTS), key + " plan")


def case(job, key, binary, staged):
    plan = job["plan"]
    check_plan(key, plan)
    if staged:
        require(digest((staged/plan["packet"]).read_bytes()) == plan["packed"]
                and (staged/(key+".json")).read_bytes() == encode(plan), key + " staged inputs")
    inputs = {"solver": binary, "adaptive_run.py": digest((OLD.parents[1]/"adaptive_run.py").read_bytes()),
              "plan.json": digest(encode(plan)), "packed.bin": plan["packed"]}
    inputs.update({f: digest((HERE/f).read_bytes()) for f in ("packet.py", "case.py")})
    check(job, ["timeout", "960", "python3", "-B", "case.py"], inputs, 8, "20Gi")
    report = json.loads(job["progress"])
    packet = (HERE/"traces"/(key+".json.gz")).read_bytes()
    require(report["key"] == key and report["binary"] == binary
            and digest(packet) == report["trace"] and 0 <= report["momentum_error"] < 1.e-10
            and set(report["files"]) == set(NATIVE)
            and plan["originals"].items() <= report["files"].items(), key + " outputs")
    data = json.loads(gzip.decompress(packet))
    require(set(data) == set(SMALL) and all(digest(data[f].encode()) == report["files"][f]
                                          for f in NATIVE[:3]), key + " native logs")
    return read_trace(data, plan)


def traces(staged=None):
    binary = preflight()
    jobs = {**load("late.json"), **load("windows.json")}
    require(set(jobs) == set(KEYS) and len({j["name"] for j in jobs.values()}) == len(KEYS),
            "missing or repeated cases")
    positions = extract()
    answer = {}
    for key in KEYS:
        records = answer[key] = case(jobs[key], key, binary, staged)
        if key in LATE:
            continue
        base = key if key in RESTARTS else "a"+key[1]+"-coarse"
        for i, record in records.items():
            first = record[0]
            orig = positions[base][i]
            require(first["x0"] == orig["x"] and first["q0"] == orig["q"], key + " start")
            if base != key:
                ref = answer[base][i]
                require(first["g0"] == ref[0]["g0"] and first["pm0"] == ref[0]["pm0"]
                        and record[-1]["end"] == ref[-1]["end"], key + " matched start or end")
    for phase in (1, 2):
        steps = [answer[f"a{phase}-{k}"][ids()[0]] for k in ("coarse", "local")]
        require(len(steps[0]) == len(steps[1]) == 1
                and steps[0][0]["end"] == steps[1][0]["end"], "local comparison times")
    return answer
