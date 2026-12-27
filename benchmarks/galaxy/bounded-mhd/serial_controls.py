"""Audit exact-name REANA test receipts for the isolated bounded fit stages."""

import json
from pathlib import Path
import re
import sys

from records import HERE, read, require, sha


ROOT = HERE / "records/serial"
IMAGE = "sha256:aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
STAGES = {
    "owners": ("0539e31fd8e44ac2d15d7d063fc9d77cf46d84c2", "o1build", "o1rows", 8),
    "trace": ("21e425e5b7219b8d55b81b05ea64b0ef7dab44fc", "o2apre", "o2arow", 7),
    "qr": ("6a0096121050be9e517b44d387ffe4d9c16a6d3e", "qrpre", "qrrows", 9),
    "design": ("7ec9f31fe00da2db794c5867c08ecca52900220b", "dmpre", "dmrows", 7),
}


def configuration(stage):
    revision, pre, group, count = STAGES[stage]
    log = (ROOT / (stage + "-build.txt")).read_text().splitlines()
    require(log[0].startswith("rustc 1.101.0 ") and log[3:] == ["COMPLETE"], stage)
    archive, executable = [line.split()[0] for line in log[1:3]]
    script = (ROOT / (stage + ".sh")).read_bytes()
    names = re.findall(r"^grep -Fx '([a-z0-9_:]+): test' inventory$", script.decode(), re.MULTILINE)
    require(len(names) == len(set(names)) == count, "test names")
    expected = [executable + "  observations", "4294967296", revision, archive,
                *(n + ": test" for n in names), "verified"]
    return pre + revision[:7], group + revision[:7], sha(script), executable, expected, names


def job(folder):
    task = (folder / "intent").read_text().strip() + ".1"
    status, = read(folder / "status.last")
    require(task == "oc3-" + folder.parent.name + "-" + folder.name + ".1"
            and status["name"] + "." + str(status["run_number"]) == task, task)
    step, = read(folder / "reana.yaml")["workflow"]["specification"]["steps"]
    require(step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == "1"
            and step["kubernetes_memory_limit"] == "4Gi"
            and step["environment"].endswith("@" + IMAGE), task)
    return dict(job=task, status=status["status"], started=status["started"], ended=status["ended"],
                progress=(folder / "out/progress").read_text(),
                receipt=(folder / "out/receipt").read_text())


def completed(row, digest):
    receipt = row["receipt"].splitlines()
    require(row["status"] == "finished" and row["started"] <= row["ended"]
            and "x86_64" in receipt and digest + "  solver" in receipt
            and receipt[-1] == "status 0", row["job"])
    return row["progress"].splitlines()


def check(stage, data, build_only):
    pre, group, script, binary, inventory, names = configuration(stage)
    build = data["build"]
    require(build["job"] == f"oc3-{pre}-build.1" and completed(build, script) == inventory, stage)
    if build_only:
        require(set(data) == {"build"}, stage)
        return
    require(len(data) == len(names)+1, "workflow count")
    observed = []
    for key, row in data.items():
        if key == "build":
            continue
        require(row["job"] == f"oc3-{group}-{key}.1" and row["started"] >= build["ended"], key)
        output = completed(row, binary)
        test, = [line[5:-7] for line in output if line.startswith("test ") and line.endswith(" ... ok")]
        require(output.count("running 1 test") == 1
                and any(line.startswith("test result: ok. 1 passed; 0 failed;") for line in output), key)
        observed.append(test)
    require(sorted(observed) == sorted(names), "test selection")


def main():
    stage = sys.argv[1]
    build_only = "--build-only" in sys.argv
    args = [x for x in sys.argv[2:] if x != "--build-only"]
    pre, group, _, _, _, names = configuration(stage)
    path = ROOT / (stage + ("-preflight.json" if build_only else ".json"))
    if args:
        source = Path(args[0])
        data = {"build": job(source / pre / "build")}
        if not build_only:
            for intent in sorted((source / group).glob("*/intent")):
                data[intent.parent.name] = job(intent.parent)
        check(stage, data, build_only)
        with path.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    check(stage, read(path), build_only)
    label = {"owners": "neighbour selection", "qr": "QR"}.get(stage, stage)
    if build_only:
        print(f"The {label} preflight verified all {len(names)} test names and the executable digest.")
    else:
        print(f"All {len(names)} individual {label} controls passed on the preflighted binary.")


if __name__ == "__main__":
    main()
