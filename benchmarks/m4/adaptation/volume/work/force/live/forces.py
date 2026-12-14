"""Audit the removed and replacement pair forces on the actual live orbits."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess

from verify import METHODS, LEVELS, delta, near, numbers, replay, require, rms, sha


def run(binary, side, positions):
    # The point comparison executable uses the same Rust kernels and checks
    # every force sum. Supply only masses and positions, never saved forces.
    text = "".join(" ".join(map(str, row))+"\n" for row in positions)
    output = subprocess.run([binary, str(side)], input=text, capture_output=True,
                            text=True, check=True).stdout.splitlines()
    tags = ["point", "cic"]
    if side != 8:
        tags.extend(["tree_cic", "tree_tsc"])
    require(len(output) == len(tags)*len(positions), "point comparison census")
    results = []
    for i in range(len(positions)):
        result = {}
        for j, tag in enumerate(tags):
            name, *data = output[len(tags)*i+j].split()
            require(name == tag, "unexpected point method")
            result[tag] = numbers(data, 193)
        results.append(result)
    return results


def fields(record):
    return [record[i:i+3] for i in range(1, 193, 3)]


def net(record, phase):
    return max(abs(math.fsum(phase[4*i]*g[k] for i, g in enumerate(fields(record))))
               for k in range(3))


def compare(binary, trace, method, refinement):
    replay(trace, method, refinement)
    lines = trace.split("RESUME\n")[0].splitlines()
    positions, pairs = [], []
    for i, line in enumerate(lines):
        if not line.startswith("SAMPLE "):
            continue
        row = [numbers(s.split()[2:], 13) for s in lines[i+1:i+65]]
        phase = [x for p in row for x in p[:4]]
        data = [float(line.split()[4])] + [x for p in row for x in p[10:]]
        if positions and line.split()[2] == "0":
            require(phase == positions[-1] and data == pairs[-1], "repeated force sample")
        else:
            positions.append(phase)
            pairs.append(data)
    require(len(positions) == 1+2*refinement, "endpoint census")
    baseline = run(binary, 8, positions)
    if method.startswith("tsc"):
        recorded = run(binary, int(method[3:]), positions)
        key = "tree_tsc"
    else:
        recorded = baseline
        key = "point" if method == "direct" else "cic"
    errors, old_force, new_force = [], [], []
    for position, pair, old, updated in zip(positions, pairs, baseline, recorded):
        near(pair, updated[key], "pair energy and acceleration", 1e-13)
        old_force.append(net(old["cic"], position))
        new_force.append(net(pair, position))
        target = fields(old["point"])
        errors.append(rms([delta(x, y) for x, y in zip(fields(pair), target)])/rms(target))
    require(max(old_force+new_force) <= 1e-10, "pair momentum")
    return dict(relative_rms=errors, old_net=max(old_force), new_net=max(new_force))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("refinement", type=int, choices=LEVELS)
    args = parser.parse_args()
    trace = gzip.decompress(args.trial.read_bytes())
    summary = compare(args.binary.resolve(), trace.decode("ascii"), args.method, args.refinement)
    summary.update(binary=sha(args.binary.read_bytes()), trace=sha(trace))
    print(json.dumps(summary, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
