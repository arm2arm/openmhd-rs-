"""Reduce existing native plane-collapse tables only. See ARCHIVE.md."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from cold import HERE, WANTED, p, require


def parts(row, ref):
    edge = min(15, max(1, round(16*ref["front_mass"])))
    found = {"front_edge": edge}
    for key in p.PROFILES:
        target = np.array(ref[key])
        delta = np.abs(row[key] - target)
        if key == "density":
            delta /= target
        found[key] = dict(inner=delta[:4].sum()/delta.sum(),
                          front=delta[edge-1:edge+1].sum()/delta.sum())
    return found


def measure(path, archived):
    history = p.table(path / "history.tsv")
    rows = p.box(path)
    require(set(rows) == {f"{a:.2f}" for a in p.EPOCHS}, "incomplete run")
    report = {}
    for epoch in p.EPOCHS:
        label = f"{epoch:.2f}"
        row, ref = rows[label], WANTED[label]
        row["errors"] = p.errors(row, ref)
        if archived:
            require(p.plain(row) == archived[label], "changed "+path.name+" "+label)
        i = np.flatnonzero(history["a"] == epoch)[-1]
        result = dict(merged=int(history["merged"][i]), total=row["total"], owed=row["owed"],
                      fold=row["fold"], fold_shift=row["fold"]-ref["fold"],
                      errors=row["errors"])
        if epoch <= 1:
            dark = p.table(path / f"dark-{label}.tsv")
            n = len(dark["q"])
            q = (np.arange(n)+0.75) / n  # native labels before display rounding
            template = -np.sin(2*np.pi*q)/(2*np.pi)
            offset = dark["x"] - q
            growth = (offset @ template)/(template @ template)
            result.update(growth=growth, growth_bias=growth/epoch-1,
                          residual_rms=np.mean((offset-growth*template)**2)**0.5)
            if epoch < 1:
                result["compression_excess"] = row["total"]/p.compressed(epoch)-1
                result["owed_over_compression"] = row["owed"]/p.compressed(epoch)
        if epoch in p.AFTER:
            result.update(parts=parts(row, ref), center_density=row["density"][0],
                          center_heat=row["heat"][0], center_heat_ratio=row["heat"][0]/ref["heat"][0])
        report[label] = result
    return dict(rows=report, sha256={s.name: sha256(s.read_bytes()).hexdigest()
                                    for s in sorted(path.glob("*.tsv"))})


if __name__ == "__main__":
    low, medium, fine, fine_json = map(Path, sys.argv[1:])
    normal = json.loads((HERE.parent/"rows/64-half.json").read_bytes())["64-half"]
    finer = json.loads(fine_json.read_bytes())["64-half-finer"]
    print(json.dumps({"32": measure(low, None), "64": measure(medium, normal),
                      "64f": measure(fine, finer)}, indent=1, allow_nan=False))
