"""MPICH check of a final output step that exhausts the time budget."""
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import iter_unpack
import subprocess as sp
from math import hypot, isfinite


def digest(raw):
    return sha256(raw).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def run(plan, env):
    folder = Path("box")
    folder.mkdir()
    calls = []

    def step(n, hours, stopped):
        command = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n), "./fixture",
                   "--mpi-profile-counted", "stars-zero-uv", "--dense", "4", "0.0100002",
                   str(hours), str(folder), "0.678", "1e-12", "17", "--magnetic-seed", "1e-12",
                   "--source-stops", "0.0100001,0.0100002"]
        proc = sp.run(command, env=env, capture_output=True, timeout=180)
        text = (proc.stdout+proc.stderr).decode()
        with Path("log").open("a") as out:
            out.write(text)
        messages = "STOPPED" if stopped else "COMPLETE"
        ranks = sorted(int(r) for r in re.findall(rf"SOURCE rank=(\d+) size={n} pid=", text))
        require(proc.returncode == 0 and ranks == list(range(n)) and
                text.count(messages) == n and ("COMPLETE" not in text if stopped else "STOPPED" not in text),
                messages+" on all ranks")
        calls.append(dict(command=command, ranks=ranks, message=messages, status=proc.returncode,
                          log=digest(text.encode())))

    gas = folder/"a-0.0100002.bin"
    field = folder/"b-0.0100002.bin"
    restart = folder/"restart.bin"
    if plan["case"] == "timed":
        step(2, 0, True)
        require(restart.is_file() and not gas.exists() and not field.exists(), "timed prefix")
        calls[-1]["prefix"] = digest(restart.read_bytes())
        step(3, 0, False)
    else:
        require(plan["case"] == "continuous", "control name")
        step(3, 1, False)
    data = gas.read_bytes()
    require(data.startswith(b"C3part04") and data == restart.read_bytes(), "last checkpoint")
    b = field.read_bytes()
    require(len(b) == 64*24 and all(0 < hypot(*v) < float("inf") for v in iter_unpack("<3d", b)),
            "last field")
    rows = [line.split() for line in (folder/"history.tsv").read_text().splitlines()]
    require(len(rows) == 3 and all(len(r) == 26 and all(isfinite(float(x)) for x in r) for r in rows),
            "field history")
    src = (folder/"sources.tsv").read_bytes()
    require(len(src.splitlines()) == 3 and
            [float(line.split()[1]) for line in src.splitlines()[1:]] == [.0100001, .0100002],
            "one source row per interval")
    physical = dict(gas=digest(data), comoving=digest(b), sources=digest(src),
                    history=[row[:12]+row[13:] for row in rows])
    raw = (json.dumps(physical, sort_keys=True, indent=2)+"\n").encode()
    Path("physical.bin").write_bytes(raw)
    return dict(calls=calls, physical=digest(raw))
