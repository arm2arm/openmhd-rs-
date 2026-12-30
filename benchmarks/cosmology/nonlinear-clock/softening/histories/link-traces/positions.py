"""Read-only reduction of the 19 selected IDs at the original saved epochs."""
import argparse
import gzip
import json
from math import hypot, remainder
from pathlib import Path
import sys

from packet import COLUMNS, digest, require
from stage import CLOCKS, EPOCHS, HERE, archived, ids, links


def delta(x, y, periodic=False):
    return [remainder(b - a, 100.) if periodic else b - a for a, b in zip(x, y, strict=True)]


def distance(x, y):
    return hypot(*delta(x, y, True))


def read(folder):
    selected = set(ids())
    keys = [archived("full", k)["files"] for k in CLOCKS]
    require(len({row["particles-0000.csv"] for row in keys}) == 1, "initial state")
    result = {}
    for epoch, scale in enumerate((*EPOCHS, 1.), 1):
        for clock, files in zip(CLOCKS, keys, strict=True):
            path = folder / ("eps020-" + clock) / f"particles-{epoch:04}.csv"
            require(digest(path.read_bytes()) == files[path.name], "original snapshot " + str(path))
            points = {}
            with path.open("rb") as stream:
                require(next(stream) == COLUMNS, "unexpected header")
                for i, line in enumerate(stream, 1):
                    if i not in selected:
                        continue
                    fields = line.split(b",")
                    values = list(map(float, fields[2:]))
                    require(int(fields[0]) == i and values[3:6] == [q / scale for q in values[6:]],
                            "ID or velocity")
                    points[str(i)] = dict(x=values[:3], q=values[6:])
            require(set(map(int, points)) == selected, "missing ID")
            result[f"a{epoch}-{clock}"] = points
    return (json.dumps(result, sort_keys=True) + "\n").encode()


def extract():
    data = json.loads(gzip.decompress((HERE/"positions.json.gz").read_bytes()))
    result = {k: {int(i): v for i, v in pts.items()} for k, pts in data.items()}
    old = json.loads((HERE.parent/"bridges/points.json").read_bytes())
    for k in CLOCKS:
        for i in ids():
            require(result["a3-"+k][i]["x"] == old["eps020-"+k][str(i)], "original endpoints")
    return result


def table():
    data = extract()
    fields = [k + suffix for k in CLOCKS for suffix in ("_distance", "_margin")]
    print("primary", "id1", "id2", "a", *fields, sep="\t")
    for leader, i, j in links():
        for phase, scale in enumerate((*EPOCHS, 1.), 1):
            values = []
            for key in CLOCKS:
                points = data[f"a{phase}-{key}"]
                length = distance(points[i]["x"], points[j]["x"])
                values.extend((f"{length:.9f}", f"{length - .3125:.9f}"))
            print(leader, i, j, scale, *values, sep="\t")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", type=Path)
    opt = cli.parse_args()
    if opt.native:
        sys.stdout.buffer.write(read(opt.native))
    else:
        table()
