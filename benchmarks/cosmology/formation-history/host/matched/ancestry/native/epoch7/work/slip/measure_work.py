"""One REANA replay from the original C2 endpoint. All output goes to a private copy."""
import gzip
import json
from math import fsum, isfinite
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from cosmic_groups import require
from lineage import tracked
from opening import origin
from probe import SOURCE, GAS, FLOW
from trajectory import digest, gas


def install():
    build = json.loads(Path("build.json").read_bytes())
    require(build["revision"] == SOURCE and build["status"] == "finished" and
            build["probe"]["flow"] == FLOW and build["probe"]["gas"] == GAS and
            [r["name"] for r in build["commands"]] == ["fmt", "clippy", "ids", "solver"] and
            all(r["status"] == 0 for r in build["commands"]), "unexpected build")
    archive = Path("solver.gz").read_bytes()
    require(digest(archive) == build["solver"]["gz"], "archive")
    binary = gzip.decompress(archive)
    require(digest(binary) == build["solver"]["raw"], "solver")
    Path("cosmic-box").write_bytes(binary)
    Path("cosmic-box").chmod(0o700)
    require(os.environ["RAYON_NUM_THREADS"] == "16" and len(os.sched_getaffinity(0)) >= 16,
            "CPU allocation")
    return digest(binary)


def invoke(side, end):
    argv = ["./cosmic-box", "gas-collapsing", "unused.csv", str(128//side),
            repr(end), "0", "box", "--dark-ids"]
    task = subprocess.run(argv, capture_output=True, text=True)
    print(task.stdout[-800:], task.stderr[-500:], flush=True)
    require(task.returncode == 0, "box replay")
    return dict(argv=argv, stdout=task.stdout.strip())


def run(side):
    binary = install()
    prior = json.loads(Path("prior.json").read_bytes())
    frame = prior["frames"][-1]
    require(prior["plan"]["side"] == side and prior["restart_equal"] and
            prior["plan"]["kind"] == "native" and frame["a"] == .4, "trajectory")
    box = Path("box")
    box.mkdir()
    for name in ("motion.txt", "a-0.0156.bin", "a-0.0156.bin.ids", "history.tsv",
                 "restart.bin", "restart.bin.ids"):
        shutil.copyfile(Path("donor/box")/name, box/name)
    initial = (box/"a-0.0156.bin").read_bytes()
    require(origin(initial, side) == (box/"a-0.0156.bin.ids").read_bytes() and
            (box/"motion.txt").read_text().strip() == "gas-collapsing" and
            (box/"history.tsv").read_text().splitlines() == prior["history"], "opening")

    def snapshot():
        raw = (box/"restart.bin").read_bytes()
        ids = (box/"restart.bin.ids").read_bytes()
        a, _, _ = tracked(initial, raw, ids, side**3)
        steps, retries = struct.unpack_from("<2d", raw, 8)
        return dict(a=a, steps=steps, repeated=retries, state=digest(raw), ids=digest(ids),
                    gas=gas(raw, side, frame["gas"]["gas_mass"]))

    first = snapshot()
    require(all(frame[k] == first[k] for k in ("a", "steps", "repeated", "state", "ids"))
            and first["repeated"] == 0 and frame["gas"]["heat"] == first["gas"]["heat"],
            "unverified starting point")
    before = {p.name: digest(p.read_bytes()) for p in box.iterdir()}
    restore = invoke(side, .4)
    require("COMPLETE" in restore["stdout"] and "PROBE" not in restore["stdout"] and
            before == {p.name: digest(p.read_bytes()) for p in box.iterdir()}, "restore")
    step = invoke(side, .5)
    last = snapshot()
    require("STOPPED" in step["stdout"] and last["steps"] == first["steps"] + 1 and
            .4 < last["a"] < .5 and last["repeated"] == 0, "one accepted step")
    rows = []
    for line in step["stdout"].splitlines():
        if line.startswith("PROBE "):
            _, count, ds, strength, raw = line.split(maxsplit=4)
            values = json.loads(raw)
            require(int(count) == side**3 and len(values) == 6 and all(map(isfinite, values))
                    and float(ds) > 0 and float(strength) > 0, "substep")
            rows.append(dict(ds=float(ds), strength=float(strength), work=values))
    require(rows, "missing work")
    total = [fsum(v) for v in zip(*(row["work"] for row in rows))]
    heat = first["gas"]["heat"]
    old, new, delta, absolute, corrected, change = total
    require(absolute > 0 and corrected > 0 and heat > 0 and change >= abs(delta)
            and abs(new-old-delta) < 1e-10*absolute, "work sums")
    return dict(side=side, binary=binary, first=first, last=last, restore=restore, step=step,
                substeps=rows, total=total, change_over_work=change/absolute,
                change_over_heat=change/heat, signed_over_heat=delta/heat)


if __name__ == "__main__":
    result = run(int(sys.argv[1]))
    data = (json.dumps(result, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(data)
    print("Verified", digest(data))
