"""Restart a single verified native trajectory. Audit the dense output before measuring."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import balance
from piece import TOL, check, save
from score import measure
import velocity

OBSERVER = "material::collision::crossing::record_two_crossings"


def recover(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    receipts = json.loads(Path("provenance.json").read_bytes())
    job = receipts["runs"][tag]
    check(job["group"] == velocity.GROUP, "original collision")
    text = velocity.packet(Path(tag+".txt.gz").read_bytes(), job, receipts["binaries"]["sheet-force"],
                           n, rate)
    audit, frames = balance.read(text, n, rate, strain=True)
    check(audit["passed"] and audit["pairs"] == 33 and audit["frames"] == 66, "balance")
    first = n*rate//2
    inputs = [f"{n} {rate}"]+[" ".join(map(repr, row)) for row in frames[first]]
    Path("restart.txt").write_text("\n".join(inputs)+"\n")
    completed = subprocess.run(["./unit", "--exact", OBSERVER, "--nocapture"],
                               text=True, capture_output=True, timeout=600)
    print(completed.stdout, completed.stderr, flush=True)
    check(completed.returncode == 0 and "test result: ok. 1 passed; 0 failed" in completed.stdout,
          "observer exit")
    raw = Path("observed.txt").read_bytes()
    check(raw.endswith(b"\n") and b"\r" not in raw, "observer framing")
    history = text.splitlines(keepends=True)
    steps = {int(row.split()[1]): row for row in history if row.startswith("STEP ")}
    saved = {int(row.split()[1]): history[k:k+n+1] for k, row in enumerate(history)
             if row.startswith("FRAME ")}
    stream = iter(raw.decode("ascii").splitlines(keepends=True))
    observed = {}
    common = 0
    stats = dict(max_energy=0., max_momentum=0., max_entropy_error=0., max_work=0.,
                 max_impulse=0., max_ratio_error=0., max_reflection=0., max_exchange=0.)
    previous = None
    for j in range(first, first+8*rate+1):
        if j != first:
            check(next(stream) == steps[j], f"original STEP {j}")
        lines = [next(stream) for _ in range(n+1)]
        check(lines[0] == f"FRAME {j}\n", "frame order")
        if j in saved:
            check(lines == saved[j], f"original FRAME {j}")
            common += 1
        cells = []
        for i, line in enumerate(lines[1:]):
            label, index, x, q, e = line.split()
            check(label == "CELL" and index == str(i), "cell order")
            cells.append((float(x), float(q), float(e)))
        observed[j] = cells
        here = balance.state(cells)
        energy = abs(here["energy"]-audit["initial"]["energy"])
        momentum = abs(here["momentum"])
        check(max(energy, momentum) <= 1e-11, "frame balance")
        stats["max_energy"] = max(stats["max_energy"], energy)
        stats["max_momentum"] = max(stats["max_momentum"], momentum)
        stats["max_reflection"] = max(stats["max_reflection"], here["reflection"])
        if previous is not None:
            pair = balance.pair(observed[j-1], cells, audit["dt"], strain=True)
            data = dict(zip(balance.FIELDS, map(float, steps[j].split()[2:])))
            for key, fields in ((here, balance.SNAPSHOT), (pair, balance.PAIRED)):
                for name in fields:
                    tol = 1e-15 if name == "max_work" else 1e-13
                    check(abs(key[name]-data[name]) <= tol, f"step {j} measured {name}")
            for name in ("max_work", "max_impulse", "max_ratio_error"):
                stats[name] = max(stats[name], pair[name])
            error = abs(here["entropy"]-previous["entropy"]-pair["predicted_entropy_change"])
            check(error <= 1e-10, "integrated entropy")
            exchange = abs((here["kinetic"]-previous["kinetic"])+
                           (here["internal"]-previous["internal"]))
            check(exchange <= TOL, "full-box kinetic and thermal energy")
            stats["max_entropy_error"] = max(stats["max_entropy_error"], error)
            stats["max_exchange"] = max(stats["max_exchange"], exchange)
        else:
            start = here
        previous = here
    check(next(stream, None) is None and common == 1+2*(256//n), "common frame inventory")
    change = {name: here[name]-start[name] for name in ("kinetic", "internal", "energy", "entropy")}
    result = dict(archive=job["output_sha256"], workflow=job["name"], original_pairs=audit["pairs"],
                  observed_sha256=sha256(raw).hexdigest(), matched_steps=8*rate, common_frames=common,
                  frame_count=len(observed), start=first, end=first+8*rate, change=change, **stats)
    return n, rate, observed, result


def main(tag):
    n, rate, frames, audit = recover(tag)
    print("MATCH", tag, audit["matched_steps"], audit["common_frames"], flush=True)
    scores, trace = measure(n, rate, frames)
    save("trace.json", trace)
    save("summary.json", dict(tag=tag, audit=audit, scores=scores))


if __name__ == "__main__":
    main(sys.argv[1])
