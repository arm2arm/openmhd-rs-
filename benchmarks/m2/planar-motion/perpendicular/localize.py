"""Exploratory spatial breakdown of the measured errors. No new pass criteria."""
import argparse
import csv
from math import fsum
from pathlib import Path

from reduction import B, TIME, close, jump

FIELDS = ("rho", "p", "bz")
REGIONS = ("downstream", "cut", "next", "farther")


def partition(cells, front):
    """Split either side into whole downstream, cut, first whole upstream and beyond."""
    result = {k: [] for k in REGIONS}
    for side in (-1, 1):
        ordered = sorted((c for c in cells if (c["center"]-.5)*side > 0),
                         key=lambda c: abs(c["center"]-.5))
        seen = False
        for c in ordered:
            distance = abs(c["center"]-.5)-front
            if distance <= -.5*c["width"]:
                region = "downstream"
            elif distance < .5*c["width"]:
                region = "cut"
            else:
                region = "farther" if seen else "next"
                seen = True
            result[region].append(c)
    close(fsum(c["weight"] for group in result.values() for c in group), 3/8, "coverage")
    return result


def breakdown(cells, snapshot):
    front = float(jump()[0])*TIME
    scale = {k:fsum(c["weight"]*c["exact_"+k] for c in cells) for k in FIELDS}
    rows = []
    for name, group in partition(cells, front).items():
        row = dict(tag=snapshot["tag"], region=name, planes=len(group),
                   length=fsum(c["weight"] for c in group))
        for key in FIELDS:
            deltas = [c["weight"]*(c[key]-c["exact_"+key])/scale[key] for c in group]
            row[key+"_l1"] = fsum(map(abs, deltas))
            row[key+"_bias"] = fsum(deltas)
        # Exact advection of a perpendicular field keeps Bz / rho = B1, even in a cut cell.
        mismatch = [c["weight"]*(c["bz"]-float(B)*c["rho"])/scale["bz"] for c in group]
        row["mismatch_l1"] = fsum(map(abs, mismatch))
        row["mismatch_bias"] = fsum(mismatch)
        close(row["bz_bias"], row["rho_bias"]+row["mismatch_bias"], "signed field balance")
        rows.append(row)
    for k in FIELDS:
        for norm in ("l1", "bias"):
            key = k+"_"+norm
            close(fsum(r[key] for r in rows), float(snapshot[key]), key)
    return rows


def final_rows(path):
    with path.open() as stream:
        return [r for r in csv.DictReader(stream) if float(r["time"]) == TIME]


def localize(folder):
    cells = final_rows(folder/"cells.csv")
    rows = []
    for snapshot in final_rows(folder/"snapshots.csv"):
        sample = [{k:float(v) for k,v in c.items() if k not in ("tag","mode","kind")}
                  for c in cells if c["tag"] == snapshot["tag"] and float(c["weight"]) > 0.]
        parts = breakdown(sample, snapshot)
        rows.extend(parts)
        print(snapshot["tag"], "Bz L1 (%) by region and total |Bz−0.8ρ| (% of reference Bz)",
              *(f"{100*q['bz_l1']:.5f}" for q in parts),
              f"{100*fsum(q['mismatch_l1'] for q in parts):.5f}")
    with (folder/"regions.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    localize(parser.parse_args().directory)
