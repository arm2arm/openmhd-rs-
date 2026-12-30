"""Measure the initial and midpoint separations of the two changed pairs."""
import argparse
import json
from math import hypot
from pathlib import Path

from check import collect, TARGET
from plans import HERE, plans
from packet import ITEM, digest, require
from positions import delta


def extract(path, records, positions):
    plan = dict(plans())["refresh"]
    packed = path.read_bytes()
    require(digest(packed) == plan["packed"], "original input")
    rows = {str(i): ITEM.unpack_from(packed, 8+(i-1)*ITEM.size)[:3]
            for i in [TARGET, *(int(p["id"]) for p in records)]}
    require(list(rows[str(TARGET)]) == positions, "original target")
    print(json.dumps(rows, sort_keys=True, indent=2))


def table(records, positions):
    x = json.loads((HERE/"initial.json").read_bytes())
    require(x[str(TARGET)] == positions, "target position")
    print("id", "old_pair_bin", "new_pair_bin", "r_start", "r_mid", "relative_change",
          "change_per_old_interval_eps", "scaled_to_new_width_eps", sep="\t")
    for row in records:
        i = row["id"]
        before = delta(positions, x[i], True)
        after = [float(row["d"+axis]) for axis in "xyz"]
        diff = hypot(*delta(before, after, True))
        b, c = [max(2, int(row[k])) for k in ("old", "new")]
        values = [hypot(*before), hypot(*after), diff, diff / (2**b * .02), diff / (2**c * .02)]
        print(i, b, c, *(f"{v:.12g}" for v in values), sep="\t")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--packet", type=Path)
    opt = cli.parse_args()
    states, records, _ = collect(baselines_only=True)
    target = states["refresh"][TARGET][0]["x0"]
    if opt.packet:
        extract(opt.packet, records, target)
    else:
        table(records, target)
