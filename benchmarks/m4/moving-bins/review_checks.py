"""Compact provenance for locked workspace, MPI, and moving release tests."""
import json
from pathlib import Path
import re
import sys
import review


def inspect(root, name):
    folder = root/name
    out, uid = review.outputs(folder)
    out = out/"outputs"
    build = review.read(out/"build.json")
    source = review.read(folder/"stage/snapshot.json")["source_revision"]
    review.require(build["source"] == source and source.startswith(root.name) and build["passed"]
                   and build["snapshot"] == review.digest(folder/"stage/snapshot.json")
                   and build["runtime"] == review.digest(out/"runtime.json"), "build identity")
    commands = []
    tests = dict(passed=0, failed=0, ignored=0)
    for i, c in enumerate(build["commands"]):
        log = out/f"log{i}.txt"
        review.require(c["status"] == 0 and c["sha"] == review.digest(log), "verified command")
        args = [Path(a).name if a.startswith("/") else a for a in c["cmd"]]
        commands.append(dict(command=args, sha256=c["sha"], status=c["status"]))
        if args[:2] == ["cargo", "test"] and "--no-run" not in args:
            counts = re.findall(r"test result: ok. (\d+) passed; (\d+) failed; (\d+) ignored;", log.read_text())
            review.require(len(counts) > 0, "missing test results")
            for row in counts:
                for key, n in zip(tests, row):
                    tests[key] += int(n)
    review.require(tests["failed"] == 0, "failed tests")
    return dict(workflow=uid, build_sha256=review.digest(out/"build.json"), source=source,
                snapshot=build["snapshot"], commands=commands, tests=tests,
                test_environment=build.get("test_env", {}))


def check(root):
    names = ["moving-tests", "mpi", "mpi-tests"] if (root/"moving-tests").is_dir() else [
        review.build_dir(root).name, "suite-opt1", "motion-regressions", "restart-debug", "mpi", "mpi-tests"]
    result = {name:inspect(root, name) for name in names}
    if "motion-regressions" in result:
        public = result["motion-regressions"]
        meta = review.read(root/"motion-regressions/state/outputs/outputs/build.json")
        runs = {}
        for folder in sorted(root.glob("motion-*")):
            if folder.name in ("motion-build", "motion-release","motion-regressions"):
                continue
            out, uid = review.outputs(folder)
            spec = review.read(folder/"stage/case.json")
            log = out/"log.txt"
            review.require(spec["source"] == public["source"] and spec["parent"] == public["workflow"]
                           and spec["binary"] == meta["binary_sha256"] and spec["case"] in log.read_text()
                           and "1 passed; 0 failed" in log.read_text(), "separate geometry regression")
            runs[spec["case"]] = dict(workflow=uid, log_sha256=review.digest(log))
        review.require(result["suite-opt1"]["tests"]["ignored"] == len(runs) == 10
                       and result["restart-debug"]["tests"]["passed"] == 1, "full geometry coverage")
        public.update(binary=meta["binary_sha256"], release_regressions=runs)
    return result


if __name__ == "__main__":
    result = check(Path(sys.argv[1]))
    for key, item in result.items():
        print(key, item["tests"])
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
