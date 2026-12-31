"""Print a human-readable event index for the affected clock square."""
import csv
import gzip
import json
import sys


def events(pair):
    for side, flags, kind in (("left", "splits", "split"), ("right", "mergers", "merger")):
        for g in pair[side]:
            anchor = (side, g["leader"], g["size"])
            best = (g["best_leader"], g["best_size"], g["shared"])
            if not g["reciprocal"]:
                yield "unpaired", *anchor, *best
            if g["leader"] in pair[flags]:
                for link in g["dominated"]:
                    yield kind, *anchor, link["leader"], link["size"], link["shared"]
            if side == "left" and g["reciprocal"]:
                for edge in (128, 256, 512):
                    if (g["size"] < edge) != (g["best_size"] < edge):
                        move = "up" if g["size"] < edge else "down"
                        yield move+str(edge), *anchor, *best


if __name__ == "__main__":
    with gzip.open(sys.argv[1]) as f:
        report = json.load(f)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["left", "right", "event", "anchor", "id", "size", "other_id", "other_size", "shared"])
    for name, row in report["pairs"].items():
        if name.startswith("eps020_"):
            for event in events(row):
                writer.writerow([row["source"], row["target"], *event])
