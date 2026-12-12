"""Recompute the rank and force comparison from two downloaded Slurm fields."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def audit(folder):
    d = json.loads((folder / "result.json").read_bytes())
    require(
        d["passed"] and d["runner"] == sha(Path(__file__).with_name("tree-force.py")),
        "run configuration",
    )
    fields = []
    for key, n in [("one", 1), ("multi", 96)]:
        row = d[key]
        diag = row["diag"]
        path = folder / f"{n}.bin"
        require(
            sha(path) == row["sha256"]
            and int(diag["ranks"]) == n
            and int(diag["particles"]) == d["side"] ** 3,
            "field or layout",
        )
        field = np.fromfile(path, dtype="<f8").reshape(d["side"] ** 3, 7)
        require(np.isfinite(field).all(), "field range")
        fields.append(field)
        stats = row["stats"]
        require([int(s["tree"]["rank"]) for s in stats] == list(range(n)), "rank inventory")
        cores = {(s["binding"]["node"], c) for s in stats for c in s["binding"]["cpus"]}
        require(
            len(cores) == n and all(len(s["binding"]["cpus"]) == 1 for s in stats), "core affinity"
        )
        if n > 1:
            require(
                all(
                    sum(host == node for host, _ in cores) == 48 for node in ("nnew001", "nnew002")
                ),
                "node allocation",
            )
        for count in ("groups", "pairs", "exact"):
            require(int(diag[count]) == sum(int(s["tree"][count]) for s in stats), "pair inventory")
        require(all(int(s["tree"]["pairs"]) > 0 for s in stats), "idle rank")
        work = np.array([int(s["tree"]["exact"]) + int(s["tree"]["groups"]) for s in stats])
        g = field[:, 4:]
        net = np.linalg.norm(g.sum(axis=0)) / np.linalg.norm(g, axis=1).sum()
        mass = 3 * 0.3 * 50**3 / (8 * np.pi * len(g))
        closure = abs(0.5 * mass * field[:, 3].sum() / float(diag["energy"]) - 1)
        require(max(net, closure) < 1e-10, "budgets")
        print(
            n,
            "seconds",
            row["wall"],
            "max/mean interactions",
            float(work.max() / work.mean()),
            "critical tree",
            max(float(s["tree"]["short"]) for s in stats),
            "critical exchange",
            max(float(s["tree"]["exchange"]) for s in stats),
            "fft",
            diag["fft"],
            "net",
            net,
            "closure",
            closure,
        )
    a, b = fields
    one, multi = d["one"]["diag"], d["multi"]["diag"]
    require(all(one[k] == multi[k] for k in ("input", "pairs", "groups", "exact")), "tree identity")
    for start, stop, key in [(0, 3, "short"), (3, 4, "potential"), (4, 7, "total")]:
        error = np.linalg.norm(a[:, start:stop] - b[:, start:stop]) / np.linalg.norm(
            a[:, start:stop]
        )
        require(
            error < 1e-10 and np.isclose(error, d["relative"][key], rtol=1e-10, atol=1e-28),
            "relative error",
        )
        print(key, error)
    require(abs(float(multi["energy"]) / float(one["energy"]) - 1) < 1e-10, "short energy")
    print("counts", one["pairs"], one["exact"], one["groups"])


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
