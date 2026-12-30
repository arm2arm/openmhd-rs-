"""Print a one-row-per-target index to the complete archive."""
import csv
import gzip
import json
import sys


def rows(report):
    for name, pair in report["comparisons"].items():
        for item in pair["targets"]:
            left, right, match = (item[k] for k in ("parent", "child", "match"))
            a, b = left["halo"], right["halo"]
            best = match["candidates"][0]
            yield (name, a["leader"], b["leader"], match["unique_reciprocal"],
                   a["fof"]["count"], b["fof"]["count"], best["shared"], best["lost"],
                   best["gained"], match["second"], item["offset"], a["r90"], b["r90"],
                   *(s["mass"] for c in (left, right) for s in c["spheres"]),
                   *(c[scope]["volume"] for c in (left, right) for scope in ("fof_trace", "outer_trace")))


if __name__ == "__main__":
    with gzip.open(sys.argv[1]) as stream:
        report = json.load(stream)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("comparison", "parent", "child", "unique_reciprocal", "Nparent", "Nchild",
                     "shared_mass", "lost_mass", "gained_mass", "runner_up_mass", "offset",
                     "parent_r90", "child_r90", "parent_Mhalf", "parent_Mone", "parent_Mtwo",
                     "child_Mhalf", "child_Mone", "child_Mtwo", "parent_Vfof", "parent_Vtwo",
                     "child_Vfof", "child_Vtwo"))
    for row in rows(report):
        writer.writerow([format(v, ".10g") if isinstance(v, float) else v for v in row])
