"""Exploratory phase audit after an atomic run ended dense but formed no stars."""
import gzip
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from struct import iter_unpack, unpack_from
import sys

from compare import COLD, SN
from reference import MP, X, need
from response import invoke, sha
from volume import identity, ledger


def inspect(parent):
    doc = json.loads(Path("trajectory.json").read_bytes())
    need(doc["passed"] and doc["parent"]["case"] == "fine" and
         doc["parent"]["rule"] == "atomic", "atomic history")
    folder = Path("box")
    raw = Path("parent.bin").read_bytes()
    data = (folder/"restart.bin").read_bytes()
    tag = identity("fine", folder, "atomic")
    need(sha256(raw).hexdigest() == doc["parent"]["sha256"] and
         sha("trajectory.json") == parent["report"], "parent")
    v = ledger(data, doc["parent"], tag, raw)
    need(all(doc["volume"][k] == value for k, value in v.items()), "volume")
    mass, length = unpack_from("<dd", data, 32+len(tag)+56+11*8)
    a, threshold = v["a"], v["threshold_kg_m3"]
    # ledger verified every page and the full digest before extraction.
    pos, selected, rows = 2048, {}, {}
    for start in range(0, v["gas_cells"], 256):
        block = data[pos:pos+256*120]
        pos += 256*120+32
        for i, row in enumerate(iter_unpack("<15d", block), start):
            m, e, _, volume = row[3:7]
            thermal = e-.5*fsum(p*p for p in row[7:10])/m
            gas = m*mass
            proper = volume*(length*a)**3
            heat = thermal*mass*1e6/a**2
            rho = gas/proper
            cold = row[11]*mass
            if rho <= threshold and cold == 0. and i not in (23997, 110448):
                continue
            selected[i] = [gas, cold, row[10]*mass, heat, proper]
            upper = COLD+.75*SN/(1+1000*(rho/threshold)**(-.8))
            rows[i] = dict(nH=rho*X/MP*1e-6, dense=rho > threshold, cold_fraction=cold/gas,
                           energy_j_kg=heat/gas, hot_limit_j_kg=upper)
    need(sum(r["dense"] for r in rows.values()) == v["dense_cells"], "dense count")
    joins, result = invoke(selected)
    key = "synthetic-atomic"
    need(abs(joins[key][0]/threshold-1) <= 1e-12, "wind and UV")
    for i, row in rows.items():
        row["phase"] = result[key, i, 8][0]
    return dict(checkpoint=v["checkpoint"], rows=rows)


if __name__ == "__main__":
    need(sha("inputs.json") == sys.argv[1], "manifest")
    inputs = json.loads(Path("inputs.json").read_bytes())
    need(all(sha(f) == h for f, h in inputs.items()), "files")
    build = json.loads(Path("build.json").read_bytes())
    need(build["status"] == "finished" and all(c["status"] == 0 for c in build["commands"])
         and build["solver"]["gz"] == inputs["solver.gz"], "build")
    solver = Path("response")
    solver.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    solver.chmod(0o700)
    need(sha(solver) == build["solver"]["raw"], "binary")
    parent = json.loads(Path("parent.json").read_bytes())
    doc = dict(parent=parent, inputs=inputs, **inspect(parent), passed=True)
    Path("result.json").write_text(json.dumps(doc, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", sha("result.json"))
