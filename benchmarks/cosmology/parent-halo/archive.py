"""Cross-clock uniform-resolution controls for the parent-halo reader."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import re
import sys

import numpy as np

from parent_halo import Catalogue, Mapping, Particle, close, require

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent/"nonlinear-clock/softening/histories/overlap"
sys.path.insert(0, str(AUDIT))
from catalogs import CLOCKS, digest, full, read, records, unpack
from ledger import BOX, N, partition

LEDGER = "7e0581417219f5c67fe5738b8a1620e0b38f1804ddcfd3ac3ae84e563eac9974"
PREFIX = "eps020-"


def controls():
    test = HERE/"test_parent_halo.py"
    scripts = {f.name: digest(f) for f in (HERE/"parent_halo.py", test)}
    folder = HERE/"controls"
    tests = sorted(re.findall(r"def test_(\w+)\(", test.read_text()))
    require(len(tests) == 10, "synthetic method inventory")
    for group, methods in (("parentbuild01", ["compile"]), ("parenttests01", tests)):
        runs = json.loads((folder/(group+".json")).read_bytes())
        require(len(runs) == len(methods), "incomplete workflow inventory")
        for key, job in zip(methods, runs):
            path = folder/(key+".txt")
            cmd = (["python3", "-m", "py_compile", *scripts] if key == "compile" else
                   ["python3", "-B", test.name, "Parent.test_"+key, "-v"])
            require(job["name"] == "c1a30-"+group+"-"+key.replace("_", "-")+".1"
                    and job["threads"] == job["cpu"] == 1 and job["memory"] == "1Gi"
                    and job["args"] == cmd and job["inputs"] == scripts
                    and job["output_sha256"] == digest(path), "changed workflow "+key)
            if key != "compile":
                text = path.read_text()
                require("test_"+key in text and "Ran 1 test" in text and text.strip().endswith("OK"),
                        "failed control "+key)
    return scripts


def inventory():
    runs = records()
    return {key: runs[PREFIX+key] for key in CLOCKS}


def particles(state, labels):
    positions = np.column_stack([state[k] for k in "xyz"]).tolist()
    for i, m, x, g in zip(state["id"].tolist(), state["mass"].tolist(), positions, labels, strict=True):
        yield Particle(i, m, tuple(x), g, "uniform")


def native(root, cases, key, initial, prior):
    folder, workflow, row = cases[key]
    folder = root/folder
    require(digest(folder/"particles-0000.csv") == row["files"]["particles-0000.csv"] == full.h.base.INITIAL,
            "changed initial state "+key)
    state = read(folder, row)
    require(np.array_equal(state["id"], initial["id"]) and np.array_equal(state["mass"], initial["mass"])
            and np.all(state["mass"] == state["mass"][0]), "unequal mass or changed IDs")
    xyz = np.column_stack([state[k] for k in "xyz"])
    labels = full.fof_labels(xyz, state["mass"], state["id"], BOX, .2).tolist()
    identity = partition(state["id"].tolist(), xyz.tolist(), labels)
    evidence = dict(workflow=workflow, packet=row["packet"], snapshot=row["files"]["particles-0003.csv"])
    require(prior["inputs"][PREFIX+key] == evidence and prior["partitions"][PREFIX+key] == identity,
            "changed C1 grouping or source")
    return Catalogue(particles(state, labels), BOX, 64), dict(**evidence, partition=identity["partition_sha256"])


def verify(rows, leaders, previous, mass):
    require(set(rows) == {g["leader"] for g in previous}, "incomplete retained inventory")
    for g in previous:
        row = rows[g["leader"]]
        best = row["candidates"][0]
        require(row["best"] == g["best_leader"] and row["ties"] == g["ties"]
                and row["reciprocal"] == g["reciprocal"]
                and close(best["shared"], g["shared"]*mass)
                and close(row["second"], g["second_shared"]*mass)
                and close(best["lost"], (g["size"]-g["shared"])*mass)
                and close(best["gained"], (g["best_size"]-g["shared"])*mass)
                and row["dominated"] == [x["leader"] for x in g["dominated"]],
                "changed overlap for "+str(g["leader"]))
    require([k for k, row in rows.items() if len(row["dominated"]) >= 2] == leaders,
            "changed majority signatures")


def export(folder, cats, start):
    folder.mkdir(parents=True, exist_ok=False)
    for name, cat in cats.items():
        with (folder/(name+".csv")).open("w", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(["id", "mass", "x", "y", "z", "group", "level"])
            for p in cat.rows.values():
                out.writerow([p.id, p.mass, *p.xyz, cat.owner[p.id], p.level])
    with (folder/"initial.csv").open("w", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(["id", "mass", "x", "y", "z"])
        out.writerows([p.id, p.mass, *p.xyz] for p in start)
    with (folder/"identity.csv").open("w", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(["parent", "child", "mass"])
        out.writerows([p.id, p.id, p.mass] for p in start)


def review(root, export_path):
    scripts = controls()
    path = AUDIT/"ledger.json.gz"
    require(digest(path) == LEDGER, "changed C1 evidence")
    prior = json.loads(gzip.decompress(path.read_bytes()))
    cases = inventory()
    initial = full.short.old.read_particles(root/cases["coarse"][0]/"particles-0000.csv",
                                           dict(particles=N, length_mpc_over_h=BOX), 1/64)
    start = list(particles(initial, range(N)))
    mass = start[0].mass
    cats, inputs, halos = {}, {}, {}
    for key in CLOCKS:
        cats[key], inputs[key] = native(root, cases, key, initial, prior)
        halos[key] = cats[key].catalogue()
    if export_path:
        export(export_path, cats, start)

    resolved = sorted((g["fof"]["count"], g["leader"]) for g in halos["coarse"]
                      if 256 <= g["fof"]["count"] < 512)
    require(len(resolved) == 35, "changed parent count")
    median = resolved[(len(resolved)-1)//2][1]
    comparisons = {}
    for left, right in (("coarse", "local"), ("coarse", "fine"), ("coarse", "joint"), ("local", "joint")):
        name = left+"_"+right
        previous = prior["pairs"]["eps020_"+name]
        match = Mapping(cats[left], cats[right], ((p.id, p.id, p.mass) for p in start))
        match.initial(start)
        verify(match.forward, previous["splits"], previous["left"], mass)
        verify(match.reverse, previous["mergers"], previous["right"], mass)
        targets = [median, 742, 234278, 5580, 1549] if left == "coarse" else [741, 1550]
        comparisons[name] = dict(forward=match.forward, reverse=match.reverse,
                                 targets=[match.target(k) for k in targets])
        del match
    return dict(schema="openmhd-parent-halo-controls-v1", box=BOX, initial_a=1/64, a=1.,
                mass_unit="1e10 Msun/h", length_unit="comoving Mpc/h", particle_mass=mass,
                cutoff=64, linking_ratio=.2, classification="uniform", representative=median,
                solver=full.h.base.SOLVER, initial=full.h.base.INITIAL, inputs=inputs, ledger=LEDGER,
                reader=scripts, catalogues=halos, comparisons=comparisons)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--unpack", type=Path)
    mode.add_argument("--export", type=Path)
    args = cli.parse_args()
    if args.list or args.unpack:
        for folder, workflow, row in inventory().values():
            if args.list:
                print(folder, workflow)
            else:
                unpack(args.unpack/folder/"trajectory.tar.gz", args.root/folder, row)
    else:
        print(json.dumps(review(args.root, args.export), sort_keys=True, separators=(",", ":"), allow_nan=False))
