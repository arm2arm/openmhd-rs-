"""Run on Newton. decide.py SIDE FOLDER OUT.json [COARSE.json]"""
import json
from pathlib import Path
import sys

import numpy as np

from trace import ROWS, SEED, digest, field, potential
import tables


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bins(box):
    rows = {tuple(b["over"]): b for b in box["bins"]}
    require(len(rows) == len(box["bins"]), "duplicate bin")
    return rows


def factor(x, y):
    require(min(x, y) > 0 and np.isfinite([x, y]).all(), "invalid comparison")
    return max(x/y, y/x)


def internal(side, history, box):
    bare = tables.last(tables.ANGLED / f"angled-{side}-history.tsv")
    halo = json.loads((tables.ANGLED / f"angled-{side}.json").read_text())["halo"]
    first, last = history[0], history[-1]
    require(first[0] == 1/64 and last[0] == box["a"] == 1 and
            first[1] == 0 and history.shape[1] == 26 and np.isfinite(history).all(),
            "need the full magnetic history")
    account = last[21] - last[22] - last[23] + last[24] + first[20]
    items = {
        "heat": (abs(last[3]/bare[3] - 1), 0.01),
        "halo_mass": (abs(box["halo"]["m200"]/halo["m200"] - 1), 0.01),
        "energy": (abs(last[4]/last[5]), 0.02),
        "field_account": (abs(account/last[20] - 1), 0.03),
        "mass": (abs(last[8]/first[8] - 1), 1e-10),
    }
    return {name: dict(value=float(x), limit=l, passed=bool(x <= l)) for name, (x, l) in items.items()}


def compare(side, box, history, coarse=None):
    original, other = tables.pair(side)
    rows, old, target = map(bins, (box, original, other))
    sheet = {tuple(r["over"]): r for r in tables.load(f"frozen-{side}.json")}
    require(old.keys() <= rows.keys(), "lost a native bin")
    own = internal(side, history, box)
    thin, external = [], []
    for key in sorted(old):
        x, y = rows[key], old[key]
        now, before = x["field"][1], y["field"][1]
        if key[1] <= 1:
            exact = sheet[key]["field"][1]
            ref = target[key]["field"][1]
            thin.append(dict(over=key, native=now, frozen=exact, arepo=ref,
                             vs_frozen=factor(now, exact), original_vs_frozen=factor(before, exact),
                             vs_arepo=factor(now, ref), original_vs_arepo=factor(before, ref)))
        if key not in target:
            continue
        z = target[key]
        limit = None
        if side == 64:
            require(min(x["cells"], y["cells"], z["cells"]) >= 100, "lost a comparison bin")
            middle = (key[0]*key[1])**0.5
            limit = next(bound for top, bound in tables.FACTOR if middle < top)
        external.append(dict(over=key, native=now, arepo=z["field"][1], limit=limit))
    require(len(thin) == 3, "missing a thin bin")
    for name, source, ref, limit in [
        ("volume_mean", box["volume_mean"], other["volume_mean"], 1.25),
        ("halo_mean", box["halo"]["mass_mean"], other["halo"]["mass_mean"], 4.0),
    ]:
        external.append(dict(name=name, native=source, arepo=ref, limit=limit if side == 64 else None))
    for row in external:
        row["factor"] = factor(row["native"], row["arepo"])
        if side == 64:
            row["passed"] = row["factor"] <= row["limit"]
    if side == 32:
        admission = [r["vs_frozen"] < r["original_vs_frozen"] and
                     r["vs_arepo"] < r["original_vs_arepo"] for r in thin[:2]]
        admission.append(thin[2]["vs_frozen"] <= 1.25)
        passed = all(admission) and all(r["passed"] for r in own.values())
    else:
        require(side == 64 and len(external) == 13 and coarse["side"] == 32,
                "incomplete comparison")
        lo = bins(coarse["field"])
        changes = [abs(row["native"]/lo[tuple(row["over"])]["field"][1] - 1) for row in thin]
        own["thin_change"] = dict(value=changes, limit=0.25, passed=max(changes) <= 0.25)
        admission = None
        passed = all(r["passed"] for r in [*own.values(), *external])
    return dict(side=side, internal=own, thin=thin, arepo=external,
                improvement=admission, passed=passed, field=box,
                divergence=history[-1, 17:19].tolist(), linear=int(history[-1, 25]))


def main():
    side, folder, out = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    coarse = json.loads(Path(sys.argv[4]).read_text()) if side == 64 else None
    require(side == 32 or (side == 64 and coarse["passed"]), "failed admission")
    history = np.loadtxt(folder/"history.tsv")
    path = folder / "a-1.0000.bin"
    state, b = field.ours(path, SEED)
    require(path.with_suffix(".field").read_bytes()[:8] == b"carryA07", "wrong curl")
    require(len(b) == side**3 and state["steps"] == history[-1, 1], "snapshot mismatch")
    _, mean, _ = potential(path, state["a"], len(b))
    np.testing.assert_allclose(mean, [0, 0, 1], rtol=1e-12)
    box = field.measure(state, b)
    np.testing.assert_allclose(box["volume_mean"], history[-1, 14]/SEED, rtol=1e-8)
    result = compare(side, box, history, coarse)
    result["sha256"] = {p.name: digest(p) for p in (path, path.with_suffix(".field"),
        folder/"b-1.0000.bin", folder/"history.tsv", folder/"a-0.0156.bin",
        ROWS/f"frozen-{side}.json", ROWS/f"field-{side}.json")}
    out.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    print(result["internal"], result["thin"], "passed", result["passed"])


if __name__ == "__main__":
    main()
