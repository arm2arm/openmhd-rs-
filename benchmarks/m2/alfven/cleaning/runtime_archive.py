"""Audit the archived cross-runtime receipts without executing the solver."""

import json
from pathlib import Path
from uuid import UUID

from replay import require, sha
from runtime_window import CATALOG, METHOD


ROOT = Path("tests/reference/m2c_oblique_wave/b01-runtime-20261215")
HASHES = {
    "builds.json": "37a041f5f781f9f1785ef9bbfcd4676c41e4bc1bad000d37eaac9330fb2aba34",
    "baseline.json": "0586c15f9c43e6b84d2a7fd2bbe5928994a4054334492541334dc7abe8500ea6",
    "portable-wave.json": "20cb9ea544ddc722f023fcb668c5c655a68648918a1a34fa4d224de590517119",
    "portable-norm.json": "4224363edb66c88a2beb86592eaaef8ced0438d897eda3cddf63038744b95c05",
    "reference-difference.json": "45c3eeefccc35b2bac477684f37ef953536c28444e6c2fb6f064005b946f84ed",
}
CASES = ("standing-0", "standing-2", "travelling-0", "travelling-2")
BUILDS = {
    "portable-norm": ("ec1d9217c16924d22144b6d2594388970e9c04b3",
                      "b7e7f51f0203d3ca8b3484f8dc1459d663c6c18e7ae610481a93a114a73c9f6d", 956, 335),
    "portable-wave": ("521b4fe7f667763755e0c1a80a1249f7f6ee07a3",
                      "1e5e73789044bc4e06916167bbf6d808cfdc85a6e377afbd135963272581817b", 957, 351),
}


def read(root, name):
    raw = (root/name).read_bytes()
    require(sha(raw) == HASHES[name], "receipt hash " + name)
    return json.loads(raw)


def audit(builds, baseline, trials, difference):
    require(set(builds) == set(trials) == BUILDS.keys() and set(baseline) == set(CASES), "coverage")
    workflows = set()
    jobs = set()
    outcomes = {}

    def add(workflow):
        require(str(UUID(workflow)) == workflow and workflow not in workflows, "reused workflow")
        workflows.add(workflow)

    for label, base in baseline.items():
        add(base["workflow"])
        require(base["baseline"]["binary"] == "3332532b52585df95f80f6c0c73a2ca40c22234fc7fe0812fc1fed17f836bd09"
                and base["baseline"]["source"] == "1b0d2733ec5b81f881d4d03d7c879a5015585cd0"
                and base["baseline"]["catalog"] == CATALOG and base["baseline"]["label"] == label,
                "reference build")
    for mode, (rev, binary, passed, released) in BUILDS.items():
        build = builds[mode]
        native, ws, m01 = build["native"], build["workspace"], build["release"]
        add(ws["workflow"])
        add(m01["build"])
        require(ws["totals"] == [passed, 0, 10] and native["source"] == rev == m01["source"]
                and native["binary"] == binary and native["rust"].startswith("rustc 1.85.1 ")
                and native["cargo_jobs"] == native["test_threads"] == 4, "build or test scope")
        require([c["cmd"][1] for c in ws["commands"]] == ["fmt", "clippy", "test"]
                and all(c["status"] == 0 for c in ws["commands"])
                and ws["commands"][2]["cmd"][-1] == "mhd-vector-pot/" + mode, "workspace")
        require([sum(col) for col in zip(*native["suites_per_mode"])]
                == [released, 0, 10 if mode == "portable-norm" else 0], "native suites")
        require(m01["passed"] is True and len(m01["cases"]) == 10
                and {"rigid_4_cubed_multiple_wraps", "rigid_8_cubed_multiple_wraps"} <= m01["cases"].keys(), "release suite")
        for record in m01["cases"].values():
            add(record["workflow"])
        for scope in ("bounded", "periodic"):
            errors = [m01["cases"][f"{scope}_h{n}"]["scaled_fd_error"] for n in (128, 256, 512, 1024)]
            require(all(a == 4*b > 0 for a, b in zip(errors, errors[1:]))
                    and m01["orders"][scope] == [2.0]*3, "volume-rate order")
        results = trials[mode]
        require(set(results) == set(native["step_jobs"]) == set(CASES), "four matched inputs")
        misses = []
        size = 0
        for label in CASES:
            pair = results[label]
            add(pair["workflow"])
            require(pair["job"] == native["step_jobs"][label] and pair["job"] not in jobs, "job")
            jobs.add(pair["job"])
            left, right = pair["result"], pair["comparison"]
            wave, boost = label.split("-")
            args = [METHOD + "step", wave, "catalog.txt", "4", "128", "8", boost]
            require(baseline[label]["baseline"]["args"] == args, "reference command")
            for side, version in ((left, "2.34"), (right, "2.35")):
                require(side["source"] == rev and side["binary"] == binary and side["catalog"] == CATALOG
                        and side["libc"] == ["glibc", version] and side["label"] == label
                        and side["args"] == args and side["bytes"] > 0
                        and len(bytes.fromhex(side["raw"])) == 32, "case identity")
            same = left["raw"] == right["raw"] and left["bytes"] == right["bytes"]
            require(pair["identical"] is same, "raw verdict")
            if not same:
                misses.append(label)
            size += left["bytes"]
        outcomes[mode] = dict(misses=misses, total_bytes=size)
    require(outcomes["portable-norm"]["misses"] == ["travelling-0"]
            and outcomes["portable-wave"]["misses"] == [], "changed past verdict")
    require([(r["snapshot"], r["record"], r["quantity"], r["count"]) for r in difference]
            == [(1, "CELL", "ref-gas", 3), (1, "CELL", "ref-A", 1)], "reference discrepancy")
    return outcomes


def check(root=ROOT):
    return audit(read(root, "builds.json"), read(root, "baseline.json"),
                 {name: read(root, name + ".json") for name in BUILDS},
                 read(root, "reference-difference.json"))


if __name__ == "__main__":
    print(check())
