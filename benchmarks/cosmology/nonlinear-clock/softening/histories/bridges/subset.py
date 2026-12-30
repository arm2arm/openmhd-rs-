"""Pack only the periodic components needed by the common-offset diagnostic."""
import json
from pathlib import Path
import struct
import sys


def plan_for(key, pair, bounds, static):
    i = str(pair[0])
    return dict(key=key, pair=list(pair), radius=bounds["radius"],
                bounds=bounds["pairs"][i], ids=static[key][i]["transition"]["ids"])


def subset(folder, sets, plan):
    import numpy as np
    from scipy.spatial import cKDTree

    key = plan["key"]
    data = np.fromfile(folder/(key + ".bin"), dtype=[("id", "<u8"), ("xyz", "<f8", 3)])
    speeds = np.fromfile(folder/(key + "-v.bin"), dtype="<f8").reshape(-1, 3)
    idx = {i for k in plan["pair"] for i in sets[str(k)]}
    found = set(np.searchsorted(data["id"], sorted(idx)).tolist())
    tree = cKDTree(data["xyz"], boxsize=100.)
    todo = list(found)
    while todo:
        here = tree.query_ball_point(data["xyz"][todo.pop()], plan["radius"])
        for j in here:
            if j not in found:
                found.add(j)
                todo.append(j)
    return b"".join(struct.pack("<Q6d", data["id"][j], *data["xyz"][j], *speeds[j])
                    for j in sorted(found))


def encode(plan):
    return (json.dumps(plan, sort_keys=True) + "\n").encode()


if __name__ == "__main__":
    from review import PAIRS, read, records

    folder = Path(sys.argv[1])
    rows = records()
    for key, job in read("velocities.json").items():
        bounds = json.loads(job["progress"])
        for pair in PAIRS:
            plan = plan_for(key, pair, bounds, rows)
            r = plan["bounds"]
            if r["possible"]["joined"] != r["persistent"]["joined"]:
                target = folder/(key + "-" + str(pair[0]))
                target.mkdir(exist_ok=False)
                (target/"plan.json").write_bytes(encode(plan))
                (target/"subset.bin").write_bytes(subset(folder, read("contributors.json"), plan))
