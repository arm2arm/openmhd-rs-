"""Reduce accepted N=16 steps at 1/128 intervals plus all global extrema."""
import argparse
import csv
import json
import lzma
import math
from pathlib import Path
import sys

from audit import HERE, WEIGHTS, frozen, require, sha


def export(root, group):
    series = {}
    seed = group["reference"]["initial_b2"]
    for name, run in group["weights"].items():
        raw = (root/("full-16-"+name)/"stages.txt.xz").read_bytes()
        require(sha(raw) == run["files"]["stages.txt.xz"], "stage archive")
        ref, shadow = [(1., 0.)], [(1., 0.)]
        for _, j, x in frozen.stage_records(lzma.decompress(raw).decode(), 1024):
            if j == 1:
                ref.append((x[0]/seed, x[1]/math.sqrt(seed)))
                shadow.append((x[6]/seed, x[7]/math.sqrt(seed)))
        require(series.setdefault("mesh", ref) == ref, "reference history")
        series[name] = shadow

    selected = set(range(0, 1025, 8))
    columns = {"crossings": [step/1024 for step in range(1025)]}
    for name in WEIGHTS:
        for i, key in enumerate(("energy", "axial")):
            values = [row[i] for row in series[name]]
            columns[name+"_"+key] = values
            selected.update((values.index(min(values)), values.index(max(values))))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(columns)
    for step in sorted(selected):
        writer.writerow([v[step] for v in columns.values()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    full = json.loads((HERE/"report.json").read_bytes())["groups"]["full-16"]
    export(parser.parse_args().root, full)
