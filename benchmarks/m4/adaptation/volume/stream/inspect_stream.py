"""Verify the paired cached and streaming volume-CIC archives and report costs."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re


CASES = (("mixed", 4), ("mixed", 8), ("mixed", 16), ("fixed", 8),
         ("product", 8), ("product", 16), ("product", 32))
LIMIT, DT, CAP = 1e-10, 2**-20, 4096
SHA = re.compile(r"[0-9a-f]{64}")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def packet(folder, receipt, scenario, n, method):
    key = f"{scenario}-{n}-{method}"
    job = receipt["runs"].get(key)
    require(job is not None, f"{key}: missing run")
    args = ["timeout", "900", "./solver", "stream-volume", scenario, str(n), method, "4"]
    require(job["return_code"] == 0 and job["args"] == args
            and job["inputs"] == {"solver": receipt["binaries"]["adaptive-gravity"]}
            and job["cpu"] == job["threads"] == 4 and job["memory"] == "6Gi",
            f"{key}: command, executable, resources or status")
    raw = (folder / (key + ".txt")).read_bytes()
    removed = job["trailing_lfs_removed"]
    require(type(removed) is int and 0 <= removed <= 4
            and sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw + b"\n" * removed).hexdigest() == job["output_sha256"],
            f"{key}: archived or original stdout digest")
    return parse(raw, scenario, n, method)


def force(line, gas, particles, method):
    tag, ng, np, nodes, entries, batches, pn, pe, largest, net, seconds, digest = line.split(" ")
    require(tag == "FORCE" and (ng, np) == (str(gas), str(particles)) and SHA.fullmatch(digest),
            "force inventory or digest")
    nodes, entries, batches, pn, pe, largest = map(int, (nodes, entries, batches, pn, pe, largest))
    net, seconds = float(net), float(seconds)
    require(0 <= net <= LIMIT and math.isfinite(seconds) and seconds >= 0, "net impulse or time")
    require(gas <= entries <= nodes and 1 <= batches <= gas and 1 <= pe <= pn
            and pn + batches - 1 <= nodes <= pn * batches
            and pe + batches - 1 <= entries <= pe * batches, "inconsistent batch totals")
    if method == "cached":
        require(nodes <= 16_000_000 and (batches, pn, pe, largest) == (1, nodes, entries, 0),
                "cached inventory")
    else:
        require(0 < largest <= pn <= CAP and nodes <= largest * gas, "stream capacity")
    return dict(identity=(nodes, entries, net, digest), batches=batches, peak_nodes=pn,
                peak_entries=pe, largest=largest, seconds=seconds)


def parse(raw, scenario, n, method):
    """Enforce the complete kick order, including edits before the opening kick."""
    require(re.fullmatch(rb"[ -~\n]+", raw) and raw.endswith(b"\n"), "expected LF ASCII")
    lines = raw.decode("ascii").splitlines()
    static = scenario == "product"
    require(len(lines) == (3 if static else 14)
            and lines[0] == f"STREAM_V1 {scenario} {n} {method} {CAP}", "header or length")
    end, rss = lines[-1].split(" ")
    require(end == "END" and int(rss) > 0, "missing Linux high-water RSS")
    forces, steps, bounds = [], [], []
    if static:
        forces.append(force(lines[1], n**3, n**3, method))
    else:
        for i in range(1, 5):
            gas = 64 + (i % 2 if scenario == "mixed" else 0)
            for kick in (3 * i - 2, 3 * i - 1):
                forces.append(force(lines[kick], gas, 64, method))
            line = lines[3 * i]
            tag, index, time, count, pressure, gcl, projection, work, digest = line.split(" ")
            require((tag, index, count) == ("STEP", str(i), str(gas)) and float(time) == i * DT
                    and SHA.fullmatch(digest), f"step {i}: clock, owners or checkpoint")
            p, *errors = map(float, (pressure, gcl, projection, work))
            require(math.isfinite(p) and p > 0 and all(0 <= x <= LIMIT for x in errors),
                    f"step {i}: pressure, GCL, projection or work")
            steps.append(line)
            bounds.append((p, *errors))
    stats = dict(peak_rss_kib=int(rss), seconds=math.fsum(f["seconds"] for f in forces),
                 sum_batches_per_pass=sum(f["batches"] for f in forces),
                 max_batches_per_pass=max(f["batches"] for f in forces),
                 **{k: max(f[k] for f in forces) for k in ("peak_nodes", "peak_entries", "largest")})
    return [f["identity"] for f in forces], steps, bounds, stats


def pair(folder, receipt, scenario, n):
    forces, steps, bounds, cached = packet(folder, receipt, scenario, n, "cached")
    other, checkpoints, _, stream = packet(folder, receipt, scenario, n, "stream")
    require(forces == other, f"{scenario}-{n}: different force, node/entry count or net impulse")
    require(steps == checkpoints, f"{scenario}-{n}: different step or checkpoint")
    result = dict(forces=len(forces), steps=len(steps), max_nodes=max(f[0] for f in forces),
                  max_entries=max(f[1] for f in forces), worst_net=max(f[2] for f in forces),
                  cached=cached, stream=stream,
                  peak_cached_over_stream={k: cached[k] / stream[k] for k in ("peak_nodes", "peak_entries")},
                  stream_over_cached={k: stream[k] / cached[k] if cached[k] else None
                                      for k in ("seconds", "peak_rss_kib")})
    if bounds:
        p, gcl, projection, work = zip(*bounds)
        result.update(min_pressure=min(p), max_gcl=max(gcl), max_projection=max(projection),
                      max_absolute_work_residual=max(work))
    return result


def review(folder):
    receipt = json.loads((folder / "provenance.json").read_bytes())
    binary = receipt["binaries"]["adaptive-gravity"]
    require(SHA.fullmatch(binary), "invalid solver digest")
    pairs = {f"{s}-{n}": pair(folder, receipt, s, n) for s, n in CASES}
    return dict(revision=receipt["revision"], solver_sha256=binary, pairs=pairs,
                matched_forces=sum(p["forces"] for p in pairs.values()),
                matched_steps=sum(p["steps"] for p in pairs.values()),
                worst_net=max(p["worst_net"] for p in pairs.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(review(parser.parse_args().directory), indent=2, allow_nan=False))
