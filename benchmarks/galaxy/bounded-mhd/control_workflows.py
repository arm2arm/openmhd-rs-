"""Reconcile the 51 completed control jobs with the retained REANA submission files.

Pass the private download root once for collection. Replay never submits a job.
"""

import json
import lzma
from pathlib import Path
import sys

from control_report import ARCHIVE, PIN, PILOT, PREFIX
from records import HERE, PINS, read, read_tar, require, sha


IMAGE = "sha256:aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
WHEEL = "mpmath-1.3.0-py3-none-any.whl"
WHEEL_HASH = "a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c"
TARGET = HERE / "records/control-workflows.json.xz"
EVIDENCE = "5622803c367ad75e6f54d776a93b6081dacb4e655e899baacf7cc2ee8c827c50"
DIRECTORY = "benchmarks/galaxy/bounded-mhd/"
COMPARISON = DIRECTORY + "fit-comparison/"
RUN = "timeout 900 bash execute.sh > receipt 2>&1"


def controls():
    raw = (HERE / "records/controls.json.xz").read_bytes()
    require(sha(raw) == ARCHIVE, "controls")
    return json.loads(lzma.decompress(raw))["jobs"]


def packets():
    common = {WHEEL: WHEEL_HASH, **read(HERE / "fit/freeze.json")["sources"]}
    for folder, pin in (("fit", PINS["fit"]), ("fit-comparison", PIN)):
        inventory = (HERE / folder / "SHA256SUMS").read_bytes()
        require(sha(inventory) == pin, folder)
        common[DIRECTORY + folder + "/SHA256SUMS"] = pin
        for line in inventory.decode().splitlines():
            digest, name = line.split("  ")
            common[DIRECTORY + folder + "/" + name] = digest
    references = {}
    for family in ("B-FIT", "B-ADJOINT"):
        path = HERE / f"records/{family}.tar.xz"
        require(sha(path.read_bytes()) == read(HERE / f"records/{family}.json")["archive_sha256"], family)
        for key, raw in read_tar(path).items():
            if key in references:
                require(key.startswith("preflight/") and references[key] == sha(raw), key)
            references[key] = sha(raw)
    return common, references


def collect(base, jobs):
    evidence = {}
    for folder in sorted(base.glob("*/intent")):
        d = folder.parent
        name = folder.read_text().strip() + ".1"
        require(name in jobs and name not in evidence, name)
        row = jobs[name]
        output = "comparison.json" if name == PREFIX + "preflight.1" else "report.json"
        status, = read(d / "status.last")
        package = d / "packet.txz"
        require(sha(package.read_bytes()) == row["packet"], name)
        members = read_tar(package)
        require(members["execute.sh"] == (d / "execute.sh").read_bytes(), name)
        require((d / "out" / output).read_bytes() == row["output"].encode()
                and (d / "out/receipt").read_bytes() == row["receipt"].encode(), name)
        config = read(d / "reana.yaml")
        step, = config["workflow"]["specification"]["steps"]
        require(config["workflow"]["type"] == "serial" and config["inputs"]["files"] == ["packet.txz"]
                and config["outputs"]["files"] == [output, "receipt"], name)
        # Keep the image digest, excluding the private registry and any endpoint.
        image = step["environment"].split("@")
        require(len(image) == 2 and image[1] == IMAGE, name)
        evidence[name] = dict(status={k: status[k] for k in ("name", "run_number", "created", "started",
                                                          "ended", "status", "progress")},
                              image=image[1], backend=step["compute_backend"], commands=step["commands"],
                              cpu=[step["kubernetes_cpu_request"], step["kubernetes_cpu_limit"]],
                              memory=step["kubernetes_memory_limit"], wrapper=members["execute.sh"].decode(),
                              members={k: sha(v) for k, v in members.items()})
    return evidence


def verify(evidence, jobs):
    common, refs = packets()
    require(evidence.keys() == jobs.keys() and len(evidence) == 51, "missing or extra workflow")
    pilot = PREFIX + "preflight.1"
    require(sha(jobs[pilot]["output"].encode()) == PILOT, pilot)
    for name, info in evidence.items():
        row, state = jobs[name], info["status"]
        require(name == state["name"] + ".1" and str(state["run_number"]) == "1"
                and state["status"] == "finished" and state["progress"] == "1/1"
                and state["created"] <= state["started"] <= state["ended"], name)
        require(info["image"] == IMAGE and info["cpu"] == ["1", "1"]
                and info["memory"] == "4Gi" and info["backend"] == "kubernetes", name)
        command = "echo '" + row["packet"] + "  packet.txz' | sha256sum -c - && tar xJf packet.txz && " + RUN
        require(info["commands"] == [command], name)
        wrapper = info["wrapper"]
        require(sha(wrapper.encode()) == row["script"] and row["script"] + "  execute.sh"
                in row["receipt"].splitlines(), name)
        files = {**common, "execute.sh": row["script"]}
        if name == pilot:
            h = refs["preflight/preflight.json"]
            files[COMPARISON + "fit-preflight.json"] = h
            action = f"preflight fit-preflight.json {h} comparison.json"
        else:
            require(state["created"] >= evidence[pilot]["status"]["ended"], name)
            result = json.loads(row["output"])
            require(PREFIX + result["id"].lower() + ".1" == name, name)
            files[COMPARISON + "comparison.json"] = PILOT
            for key in ("input.json", "reference.json", "result.json"):
                files[COMPARISON + "reference-dir/" + key] = refs[result["case"] + "/" + key]
            h = files[COMPARISON + "reference-dir/reference.json"]
            action = f"control {result['id']} comparison.json {PILOT} reference-dir {h} report.json"
        require("python3 -B reduce.py " + action + " || rc=$?" in wrapper.splitlines(), name)
        require(files == info["members"], name)


def main():
    jobs = controls()
    if len(sys.argv) == 2:
        evidence = collect(Path(sys.argv[1]), jobs)
        verify(evidence, jobs)
        with TARGET.open("xb") as f:
            f.write(lzma.compress(json.dumps(evidence, sort_keys=True).encode()))
    raw = TARGET.read_bytes()
    require(sha(raw) == EVIDENCE, "workflow evidence")
    verify(json.loads(lzma.decompress(raw)), jobs)
    print("All 51 finished workflows match their submitted packets, wrappers and archived outputs.")


if __name__ == "__main__":
    main()
