"""On REANA, check then continue one stopped sheet with the exact same binary."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from run import CASES, SOLVER, check, digest


def validate(data, case, restart):
    if case not in CASES or data["case"] != case or data["binary"] != SOLVER or data["rc"]:
        raise ValueError("case or solver mismatch")
    g, tau, grid, seed = case.split("-")
    expect = ["2" if g == "2" else "5/3", tau, grid, seed]
    if data["args"][3:7] != expect:
        raise ValueError("case parameters changed")
    state = check(restart, data)
    if state != data["checkpoint"]:
        raise ValueError("checkpoint including driver trailer changed")
    raw = restart.read_bytes()
    source_length, = struct.unpack_from("<Q", raw, 32)
    beta, = struct.unpack_from("<d", raw, 80 + source_length + 15 * 8)
    if beta != (float(tau) if state["time"] > 10 else 1e9):
        raise ValueError("cooling time mismatch")
    return state


def resume(stage, case):
    if stage not in ("check", "next") or digest(Path("solver")) != SOLVER:
        raise ValueError("unexpected restart")
    parent, saved, rows = map(Path, ("parent", "saved", "rows"))
    original = json.loads(parent.read_bytes())
    before = validate(original, case, saved)
    body = rows.read_bytes()
    if (original["log"].split()[0] != "STOPPED" or original["args"][7] != "600"
            or before["time"] >= 600 or body != original["history"].encode()
            or digest(rows) != original["history_sha256"]):
        raise ValueError("parent history or stop mismatch")
    trial = stage == "check"
    if not trial:
        probe = json.loads(Path("probe").read_bytes())
        if (probe["stage"] != "check" or probe["parent"] != digest(parent)
                or probe["rc"] or not probe["log"].startswith("COMPLETE ")
                or probe["case"] != case or probe["binary"] != SOLVER
                or probe["checkpoint"] != before or probe["history"].encode() != body):
            raise ValueError("missing exact preflight")
    folder = Path("run")
    folder.mkdir()
    state, table = folder / "restart.bin", folder / "history.tsv"
    shutil.copyfile(saved, state)
    shutil.copyfile(rows, table)
    args = original["args"].copy()
    cpus = sorted(os.sched_getaffinity(0))
    threads = str(min(16, len(cpus)))
    os.environ["RAYON_NUM_THREADS"] = threads
    args[1] = "900" if trial else "72900"
    args[7:] = [str(before["time"]) if trial else "600", "20", threads, "run"]
    data = dict(stage=stage, case=case, args=args, binary=SOLVER, cpus=cpus, parent=digest(parent))
    Path("start.json").write_text(json.dumps(data, sort_keys=True))
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    data.update(rc=result.returncode, log=result.stdout)
    if result.returncode:
        print(json.dumps(data))
        raise RuntimeError("native run failed")
    data.update(history=table.read_text(), history_sha256=digest(table))
    after = data["checkpoint"] = check(state, data)
    validate(data, case, state)
    if not table.read_bytes().startswith(body):
        raise ValueError("prior history differs")
    if trial:
        if before != after or table.read_bytes() != body or not data["log"].startswith("COMPLETE "):
            raise ValueError("restart was not byte identical")
    elif after["time"] <= before["time"] or after["steps"] <= before["steps"]:
        raise ValueError("no evolution")
    data["maps"] = {p.name: digest(p) for p in sorted(folder.glob("map-*.bin"))}
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    resume(*sys.argv[1:])
