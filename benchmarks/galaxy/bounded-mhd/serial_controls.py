"""Audit exact-name REANA test receipts for the isolated bounded fit stages."""

import json
import math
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
    "weighted": ("6c5f361a58b237c982628085f0961a67a6e57553", "wmpre", "wmrows", 15),
    "directed": ("5537a0397ee5b76190efd238cf6a25a68878cacf", "wfpre", "wfrows", 19),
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


def weighted_result(key, row, binary, names):
    """Keep scientific failures, rejecting incomplete runs and selection errors."""
    test, = [name for name in names if name.split("::")[-1].replace("_", "-") == key]
    output = row["progress"]
    require(output.splitlines().count("running 1 test") == 1
            and output.count("test " + test + " ... ") == 1, key)
    if row["status"] == "failed":
        receipt = row["receipt"].splitlines()
        require(row["started"] <= row["ended"] and "x86_64" in receipt
                and binary + "  solver" in receipt and receipt[-1] == "status 101"
                and "test result: FAILED. 0 passed; 1 failed;" in output, key)
        return "FAIL"
    completed(row, binary)
    require("test result: ok. 1 passed; 0 failed;" in output, key)
    result = output.split("test " + test + " ... ")[1].split("\n\n")[0]
    if key in ("scalar-map", "vector-map", "interior-map"):
        value, = re.findall(r"^maximum_entry_error (\S+)\nok$", result)
        require(math.isfinite(float(value)) and 0 <= float(value) <= 1e-10, key)
        return value
    if key == "thin-map":
        bounds, = re.findall(r"^rho_last (\S+) (\S+)\nkappa_lower (\S+)\nok$", result)
        lo, hi, kappa = map(float, bounds)
        require(0 < lo <= hi < 1e-10 and math.isfinite(kappa) and kappa > 1e8, key)
        return bounds
    require(result == "ok", key)
    return "pass"


def check(stage, data, build_only):
    pre, group, script, binary, inventory, names = configuration(stage)
    build = data["build"]
    require(build["job"] == f"oc3-{pre}-build.1" and completed(build, script) == inventory, stage)
    if build_only:
        require(set(data) == {"build"}, stage)
        return
    if stage == "weighted":
        # The independent review held this exact case before execution.
        # The corrected executable has a different stage and no exclusion.
        names.remove("three_d::bounded::design::tests::thin_map")
    require(len(data) == len(names)+1, "workflow count")
    if stage in ("weighted", "directed"):
        require(set(data) - {"build"} == {n.split("::")[-1].replace("_", "-") for n in names},
                "weighted selection")
        for earlier in ("owners", "trace", "qr", "design"):
            archive = read(ROOT / (earlier + ".json"))
            check(earlier, archive, False)
            require(max(r["ended"] for r in archive.values()) <= build["started"], earlier)
    observed = []
    results = {}
    for key, row in data.items():
        if key == "build":
            continue
        require(row["job"] == f"oc3-{group}-{key}.1" and row["started"] >= build["ended"], key)
        if stage in ("weighted", "directed"):
            results[key] = weighted_result(key, row, binary, names)
            continue
        output = completed(row, binary)
        test, = [line[5:-7] for line in output if line.startswith("test ") and line.endswith(" ... ok")]
        require(output.count("running 1 test") == 1
                and any(line.startswith("test result: ok. 1 passed; 0 failed;") for line in output), key)
        observed.append(test)
    if stage in ("weighted", "directed"):
        return results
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
    result = check(stage, read(path), build_only)
    label = {"owners": "neighbour selection", "qr": "QR"}.get(stage, stage)
    if build_only:
        print(f"The {label} preflight verified all {len(names)} test names and the executable digest.")
    elif stage in ("weighted", "directed"):
        failed = sorted(k for k, v in result.items() if v == "FAIL")
        print(f"Of {len(result)} executed tests on the {stage} build, {len(result)-len(failed)} passed and {len(failed)} failed.")
        for key in ("scalar-map", "vector-map", "interior-map"):
            print(f"- `{key}` maximum absolute entry error {result[key]}")
        if stage == "directed" and result["thin-map"] != "FAIL":
            lo, hi, kappa = result["thin-map"]
            print(f"The thin attempt gave a final pivot ratio in [{lo}, {hi}] and a condition lower bound of {kappa}.")
        if failed:
            print("Failed tests include " + ", ".join(f"`{k}`" for k in failed) + ".")
            raise SystemExit(1)
    else:
        print(f"All {len(names)} individual {label} controls passed on the preflighted binary.")


if __name__ == "__main__":
    main()
