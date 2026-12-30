"""Resume the five original nonmagnetic 512² sheets on REANA, with pinned libm."""
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys

import five
from probe import digest, require, runtime, ORIGINAL, LIBM

SOURCE = "0b1af22eb911550cada361425fe5eacc0bf29fc48fb9ca8996ad5015955d3e7e"
LAST = dict(zip(five.CASES, (116.25, 117., 129.75, 138.25, 128.5)))
HOLDOUT = dict(zip(five.CASES, (16, 16, 18, 15, 11)))


def archive():
    return {name: sha for sha, name in (line.split() for line in
            Path(__file__).with_name("archive.sha256").read_text().splitlines())}


def parameters(case):
    g, tau, n, seed = case.split("-")
    return ["2" if g == "2" else "5/3", tau, n, seed]


def inspect(case, raw, rows):
    """Check the whole checkpoint, including fields after the sealed payload."""
    require(case in five.CASES and len(raw) == 18874928, "case or length")
    magic, version, n, slen, src, elen, exe = struct.unpack_from("<16sQQQ32sQ32s", raw)
    require(magic == b"OPENMHD-RESTART\0" and version == 0x5348454152000005
            and n+96 == len(raw) and slen == elen == 32 and src.hex() == SOURCE
            and exe.hex() == ORIGINAL and digest(raw[:-64]) == raw[-64:-32].hex(), "checkpoint seal")
    g, tau, _, _ = parameters(case)
    config = struct.unpack_from("<3Q10dQddQdd", raw, 112)
    t = config[-1]
    require(config[:-1] == (512, 512, 1, 40., 40., 1., 1., 1.5, 2. if g == "2" else 5/3,
                            0., 0., 0., 0., 1, 0.2, float(tau), 1, 0.) and 10 < t <= 600, "sheet")
    offset = len(raw) - 64 - 72*512**2
    eta, nu, chi, heat, viscous, cells = struct.unpack_from("<5dQ", raw, offset-48)
    require((eta, nu, chi, heat, cells) == (0., .001, .06, 0., 512**2)
            and math.isfinite(viscous) and viscous >= 0, "transport")
    for cell in struct.iter_unpack("<9d", memoryview(raw)[offset:-64]):
        require(cell[0] > 0 and all(map(math.isfinite, cell))
                and cell[5:] == (0., 0., 0., 0.), "non-hydro or invalid cell")
    steps, halved, dt, held = struct.unpack("<QQdQ", raw[-32:])
    table = five.read(rows, five.BASE)
    stats = five.summary(table)
    require(not stats["violations"], "history checks")
    lag = t - stats["end"]
    delta = steps - stats["steps"]
    require(0 <= lag < 0.25 and 0 < dt <= 1/64 and math.isfinite(dt) and held <= 31
            and (delta == 0 if lag == 0 else delta > 0)
            and 0 <= halved-stats["halved"] <= 13*delta, "step trailer or snapshot time")
    return dict(sha256=digest(raw), time=t, steps=steps, halved=halved, dt=dt, held=held,
                driver=raw[-32:].hex(), cells=digest(raw[offset:-64]), rows=stats["rows"],
                last=stats["end"], history_sha256=digest(rows))


def validate_parent(stage, case, before):
    if stage == "restore":
        require(before["sha256"] == archive()["runs/"+case+"/restart.bin"]
                and before["rows"]+HOLDOUT[case] == 1+int(4*LAST[case]), "unexpected origin")
        return
    parent_file = Path("parent")
    parent = json.loads(parent_file.read_bytes())
    require(parent["case"] == case and parent["after"] == before and parent["rc"] == 0
            and parent["math"] == LIBM and parent["solver"] == ORIGINAL, "parent")
    if stage == "check":
        require(parent["stage"] in ("tail", "full") and before["time"] < 600
                and (parent["stage"] == "tail" or parent["log"].startswith("STOPPED ")), "stop")
    else:
        test = json.loads(Path("test").read_bytes())
        expected = "restore" if stage == "tail" else "check"
        require(test["stage"] == expected and test["before"] == test["after"] == before
                and test["case"] == case and test["solver"] == ORIGINAL and test["math"] == LIBM
                and test["rc"] == 0 and test["log"].startswith("COMPLETE ")
                and test["parent"] == digest(parent_file.read_bytes()), "preflight mismatch")
        if stage == "tail":
            require(parent["stage"] == "archive" and before["sha256"] ==
                    archive()["runs/"+case+"/restart.bin"], "wrong original state")


def run(stage, case):
    require(stage in ("restore", "tail", "check", "full") and case in five.CASES, "bad request")
    require(digest(Path("solver").read_bytes()) == ORIGINAL, "original solver required")
    env, data = runtime()
    saved, rows = Path("saved").read_bytes(), Path("rows").read_bytes()
    before = inspect(case, saved, rows)
    validate_parent(stage, case, before)
    trial = stage in ("restore", "check")
    end = before["time"] if trial else LAST[case] if stage == "tail" else 600
    hours, seconds = (0.2, 900) if trial else (2, 8100) if stage == "tail" else (20, 72900)
    args = ["./solver", *parameters(case), str(end), str(hours), "16", "run"]
    data.update(solver=ORIGINAL, stage=stage, case=case, args=args, before=before,
                parent=digest(Path("parent").read_bytes()))
    if not trial:
        data["test"] = digest(Path("test").read_bytes())
    folder = Path("run")
    folder.mkdir()
    state, table = folder / "restart.bin", folder / "history.tsv"
    state.write_bytes(saved)
    table.write_bytes(rows)
    Path("start.json").write_text(json.dumps(data, sort_keys=True))
    result = subprocess.run(args, env=env, capture_output=True, timeout=seconds, text=True)
    data.update(rc=result.returncode, log=result.stdout.strip(), stderr=result.stderr)
    if result.returncode:
        print(json.dumps(data, sort_keys=True))
        raise RuntimeError("native run failed")
    raw, body = state.read_bytes(), table.read_bytes()
    after = data["after"] = inspect(case, raw, body)
    require(body.startswith(rows), "history changed before restart")
    done = re.fullmatch(r"COMPLETE t = ([0-9.e+-]+) in (\d+) steps, (\d+) trials halved, \d+ s", data["log"])
    stop = re.fullmatch(r"STOPPED at t = ([0-9.e+-]+) after (\d+) steps", data["log"])
    msg = done or stop
    require(msg and float(msg[1]) == after["time"] and int(msg[2]) == after["steps"]
            and ((done and int(done[3]) == after["halved"] and after["time"] == end)
                 or (stop and stage == "full" and after["time"] < end)), "inconsistent stop")
    if trial:
        require(before == after and raw == saved and body == rows, "state changed in zero-step check")
    else:
        require(after["time"] > before["time"] and after["steps"] > before["steps"], "no evolution")
        if stage == "tail":
            require(after["rows"] == before["rows"]+HOLDOUT[case], "wrong replay length")
    data["maps"] = {p.name: digest(p.read_bytes()) for p in sorted(folder.glob("map-*.bin"))}
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    run(*sys.argv[1:])
