"""One private restart to z=1.5 or one already produced AREPO output."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

import numpy as np
from cosmic_groups import require
from lineage import tracked
import trajectory as source

BOX = Path("box")
Z10 = 1/11
OUTPUTS = [1/(1+z) for z in (7, 5, 4, 3, 2, 1.5)]


def checksum(path):
    return source.digest(path.read_bytes())


def invoke(side, end):
    args = ["./cosmic-box", "gas-collapsing", "unused.csv", str(128//side),
            repr(end), "2.5", str(BOX), "--dark-ids"]
    start = time.monotonic()
    p = subprocess.run(args, text=True, capture_output=True)
    elapsed = time.monotonic()-start
    print(p.stdout[-300:], p.stderr[-300:], flush=True)
    require(p.returncode == 0 and "COMPLETE" in p.stdout and "STOPPED" not in p.stdout,
            "incomplete run, retain the checkpoint")
    return dict(seconds=elapsed, stdout=p.stdout.strip(), argv=args)


def verify_pair(raw, labels, initial, side, epoch, mass):
    a, dm, sequence = tracked(initial, raw, labels, side**3)
    head = struct.unpack_from("<6d", raw)
    require(a == epoch and head[1].is_integer() and head[2].is_integer(), "output epoch")
    require(np.array_equal(dm[:, 0], np.frombuffer(initial, "<f8", 7*side**3, 48+128*side**3)
                           .reshape(-1, 7)[:, 0]), "changed dark mass")
    gas = source.gas(raw, side, mass)
    report = dict(a=a, state=source.digest(raw), ids=source.digest(labels),
                  steps=int(head[1]), repeated=int(head[2]), gas=gas,
                  permuted=int(np.count_nonzero(sequence != np.arange(side**3))))
    return report, dm, sequence


def advance(side, prior, original):
    frame = prior["frames"]["1"]
    require(prior["side"] == side and prior["restart_equal"] and frame["a"] == Z10, "origin epoch")
    setup = source.install()
    initial = Path("opening.bin").read_bytes()
    require(source.digest(initial) == prior["opening_digest"] and
            source.digest(source.origin(initial, side)) == prior["opening_ids"] and
            setup["binary"] == prior["setup"]["binary"], "initial identities")
    require((original/"motion.txt").read_text().strip() == "gas-collapsing", "motion")
    require((original/"history.tsv").read_text().splitlines() == prior["history"], "history")
    for suffix, key in (("", "state"), (".ids", "ids")):
        require(checksum(original/("restart.bin"+suffix)) == checksum(original/(frame["file"]+suffix))
                == frame[key], "donor pair")
    mass = prior["opening"]["gas_mass"]
    old, _, _ = verify_pair((original/"restart.bin").read_bytes(), (original/"restart.bin.ids").read_bytes(),
                            initial, side, Z10, mass)
    require(old["steps"] == frame["steps"] and old["gas"] == frame["gas"], "previous state")
    shutil.copytree(original, BOX)
    before = {p.name: checksum(p) for p in BOX.iterdir()}
    restore = invoke(side, Z10)
    require(before == {p.name: checksum(p) for p in BOX.iterdir()}, "mutating zero-duration restore")
    print("Restored", side, old["steps"], flush=True)
    live = invoke(side, .4)
    previous = old["steps"]
    frames = []
    for a in OUTPUTS:
        name = f"a-{a:.4f}.bin"
        node, dm, sequence = verify_pair((BOX/name).read_bytes(), (BOX/(name+".ids")).read_bytes(),
                                        initial, side, a, mass)
        require(node["steps"] > previous, "monotone steps")
        previous = node["steps"]
        frames.append(node)
    for suffix, key in (("", "state"), (".ids", "ids")):
        require(checksum(BOX/("restart.bin"+suffix)) == frames[-1][key], "final restart")
    history = (BOX/"history.tsv").read_text().splitlines()
    require(history[:len(prior["history"])] == prior["history"], "lost prefix")
    rows = np.array([list(map(float, s.split())) for s in history])
    require(np.isfinite(rows).all() and rows[-1, 0] == .4 and rows[-1, 1] == previous and
            np.all(np.diff(rows[:, 1]) > 0) and np.abs(rows[:, 9]).max() < 1.e-6, "history or momentum")
    end = source.export(side, 7, .4, dm, sequence)
    return dict(start=old, frames=frames, end=end, history=history, setup=setup, live=live,
                restore=restore, peak_momentum=float(np.abs(rows[:, 9]).max()), restart_equal=True)


def main(plan_digest):
    config = Path("plan.json")
    require(checksum(config) == plan_digest, "plan")
    plan = json.loads(config.read_bytes())
    for name, digest in plan["inputs"].items():
        require(checksum(Path(name)) == digest, name)
    prior = json.loads(Path("previous.json").read_bytes())
    side = plan["side"]
    source.OUTPUTS[7] = .4
    if plan["kind"] == "native":
        result = advance(side, prior, Path("../box"))
    else:
        end = source.reference(side, 7)
        require(end["a"] == prior["a"] and end["mapping"]["values_sha256"] ==
                prior["mapping"]["values_sha256"] and end["particle_mass"] == prior["particle_mass"],
                "changed reference")
        result = dict(end=end)
    result["plan"] = plan
    result["plan_sha256"] = plan_digest
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", source.digest(raw), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
