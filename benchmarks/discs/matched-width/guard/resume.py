"""Run one preflight or continuation on copies of a sealed, stopped prefix."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from checkpoints import check
from sheet import read


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def visibility():
    """Observe the launcher's inherited CPU set without changing thread settings."""
    try:
        count = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        count = None
    try:
        cpus = Path("/sys/fs/cgroup/cpuset.cpus.effective").read_text().strip()
    except OSError:
        cpus = None
    return dict(affinity_count=count, cpuset_effective=cpus)


def run(stage):
    if stage not in ("check", "resume"):
        raise ValueError(stage)
    check_only = stage == "check"
    original = json.loads(Path("parent").read_bytes())
    state, table = Path("saved"), Path("rows")
    before = check(state, original)
    body = table.read_bytes()
    history = read(body, True)
    last = history[-1]
    if (original["history"].encode() != body or digest(Path("solver")) != before["binary"]
            or not original["log"].startswith("STOPPED ") or original["rc"] != 0
            or not last["t"] <= before["time"] < last["t"]+0.25
            or before["steps"] < last["steps"] or before["halved"] < last["halved"]):
        raise ValueError("invalid parent")
    folder = Path("run")
    folder.mkdir()
    new_state, new_table = folder/"restart.bin", folder/"history.tsv"
    shutil.copyfile(state, new_state)
    shutil.copyfile(table, new_table)
    args = original["args"].copy()
    args[1] = "900" if check_only else "22500"
    args[8] = "6"
    if check_only:
        args[7] = str(before["time"])
    observed = visibility()
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    data = dict(args=args, rc=result.returncode, log=result.stdout, binary=before["binary"], before=before,
                parent=digest(Path("parent")), input_history=digest(table), history=new_table.read_text(),
                visibility=observed)
    if data["rc"] != 0:
        print(json.dumps(data, sort_keys=True))
        raise ValueError("native command failed")
    after = data["after"] = check(new_state, data)
    if not new_table.read_bytes().startswith(body):
        raise ValueError("history changed")
    current = read(new_table.read_bytes(), True)[-1]
    if check_only:
        if before != after or new_table.read_bytes() != body or not data["log"].startswith("COMPLETE "):
            raise ValueError("preflight modified the input")
    elif (after["time"] <= before["time"] or after["steps"] <= before["steps"]
          or after["halved"] < before["halved"] or not current["t"] <= after["time"] < current["t"]+0.25):
        raise ValueError("invalid continuation")
    return data


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), sort_keys=True))
