"""Read-only review of the fixed force ladder and block-clock comparisons."""

import argparse
import csv
import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
from steps import ORIGINAL, PROFILES, command, digest, initial, require

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m2/c03/recovery"))
from reduce import outputs, read


def review_build(root):
    folder = root / "tree-build"
    out, uid = outputs(folder)
    out = out / "outputs"
    build = read(out / "build.json")
    require(
        build["passed"]
        and build["source"] == read(folder / "stage/snapshot.json")["source_revision"]
        and build["snapshot"] == digest((folder / "stage/snapshot.json").read_bytes())
        and build["runtime"] == digest((out / "runtime.json").read_bytes())
        and len(build["commands"]) == 4
        and all(
            c["status"] == 0 and c["sha"] == digest((out / f"log{i}.txt").read_bytes())
            for i, c in enumerate(build["commands"])
        ),
        "tree build",
    )
    for key, meta in build["bins"].items():
        body = (out / (key + ".gz")).read_bytes()
        require(
            digest(body) == meta["compressed"]
            and digest(gzip.decompress(body)) == meta["binary_sha256"],
            "binary",
        )
    return {"parent": uid, "build": build}


def pin(folder, release, profile, exe, packed):
    out, uid = outputs(folder)
    spec = read(folder / "stage/case.json")
    recipe = release["build"]["bins"][exe]
    require(
        spec["source"] == release["build"]["source"]
        and spec["case"] == profile
        and spec["binary"] == recipe["binary_sha256"]
        and spec["parent"] == release["parent"]
        and digest((folder / "stage" / packed).read_bytes()) == recipe["compressed"],
        "run origin",
    )
    return out, {
        "workflow": uid,
        "config": spec,
        "script": digest((folder / "stage/case.py").read_bytes()),
    }


def force(root, release, name, archive):
    out, item = pin(root / ("tree-" + name), release, name, "treepm-audit", "tree.gz")
    info = {k: float(v) for k, v in [t.split("=") for t in (out / "audit.txt").read_text().split()]}
    require(
        all(math.isfinite(v) for v in info.values())
        and max(info[k] for k in ("net", "closure", "opened_error")) < 1e-11,
        "full opening",
    )
    data = (out / "forces.csv").read_bytes()
    table = list(csv.DictReader(data.decode().splitlines()))
    require(
        [(r["order"], float(r["theta"])) for r in table]
        == [(order, t) for order in ["Monopole", "Quadrupole"] for t in [0.7, 0.5, 0.3, 0.15]],
        "missing rows",
    )
    for row in table:
        require(
            row["catalog"] == name
            and int(row["pairs"]) == info["full_pairs"]
            and all(
                math.isfinite(float(x)) for k, x in row.items() if k not in ["catalog", "order"]
            )
            and float(row["net"]) < 1e-11
            and float(row["closure"]) < 1e-11
            and 0 <= int(row["exact_pairs"]) <= int(row["pairs"])
            and (int(row["groups"]) > 0) == (int(row["exact_pairs"]) < int(row["pairs"])),
            "pair or energy audit",
        )
    (archive / (name + ".csv")).write_bytes(data)
    item.update(direct=info, table_sha256=digest(data))
    print(
        name,
        info["opened_error"],
        "accepted",
        [r["groups"] for r in table[:4]],
        "quad errors",
        [float(r["combined_error"]) for r in table[4:]],
    )
    return item


def evolution(root, release, name, archive):
    out, item = pin(root / ("orbit-" + name), release, name, "cosmology-box", "box.gz")
    r = read(out / "record.json")
    scripts = {digest((HERE / "steps.py").read_bytes())}
    if name in ORIGINAL:
        scripts.add("93b7329e62805a99c14e3d300104bd863f518d54257801a3e8cf6db06c7fe398")  # 612e7256
    require(
        r["initial"] == digest(initial())
        and r["inputs"] == item["config"]
        and item["script"] in scripts,
        "trajectory inputs",
    )
    baseline, restart = r["runs"]
    require(
        all(
            baseline["files"][f"particles-000{i + 1}.csv"]
            == restart["files"][f"particles-000{i}.csv"]
            for i in [0, 1]
        ),
        "synchronized restart",
    )
    prefix, cap = command(name)
    for result in r["runs"]:
        require(
            result["command"][: len(prefix)] == prefix
            and result["command"][-3] == cap
            and float(result["snapshots"][-1]["scale_factor"]) == 0.5038,
            "clock provenance",
        )
    body = (out / "final.gz").read_bytes()
    raw = gzip.decompress(body)
    require(digest(raw) == baseline["files"]["particles-0002.csv"], "endpoint digest")
    rows = list(csv.DictReader(raw.decode().splitlines()))
    require([int(v["id"]) for v in rows] == list(range(1, 577)), "particle inventory")
    state = np.array([[float(v[k]) for k in ["x", "y", "z", "qx", "qy", "qz"]] for v in rows])
    mass = np.array([float(v["mass"]) for v in rows])
    require(
        np.all(np.isfinite(state))
        and np.all(mass == 3 * 0.3 / (8 * math.pi) / 576)
        and np.all((state[:, :3] >= 0) & (state[:, :3] < 1)),
        "mass, positions and momentum",
    )
    step_count = int(baseline["snapshots"][-1]["step"])
    levels = []
    if PROFILES[name][2]:
        for i in range(1, step_count + 1):
            bins = [b for b in r["bins"] if int(b["step"]) == i]
            require(
                sum(int(b["particles"]) for b in bins) == len(rows)
                and all(int(b["finest_intervals"]) == 2 ** (len(bins) - 1) for b in bins),
                "clock inventory",
            )
            levels.append([int(b["bin"]) for b in bins if int(b["particles"])])
    scaled = np.linalg.norm(mass @ state[:, 3:]) / np.sum(
        mass * np.linalg.norm(state[:, 3:], axis=1)
    )
    require(scaled < 1e-10, "net momentum")
    item.update(
        steps=step_count, levels=levels, momentum=float(scaled), record=r, final_sha256=digest(body)
    )
    (archive / (name + "-final.gz")).write_bytes(body)
    return item, state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--steps", action="store_true")
    parser.add_argument("--refine", action="store_true")
    args = parser.parse_args()
    args.archive.mkdir(exist_ok=True, parents=True)
    release = review_build(args.root)
    release["static"] = {
        k: force(args.root, release, k, args.archive) for k in ["uniform", "clouds", "seams"]
    }
    if args.steps or args.refine:
        states = {}
        records = {}
        for name in PROFILES:
            if not args.refine and name not in ORIGINAL:
                continue
            records[name], states[name] = evolution(args.root, release, name, args.archive)
        for k, r in records.items():
            r["comparisons"] = {}
            for ref in ["reference", "buckets", "quad"] + (
                ["finer", "bucket-half", "bucket-scaled", "bucket-quarter"] if args.refine else []
            ):
                d = states[k] - states[ref]
                d[:, :3] -= np.rint(d[:, :3])
                r["comparisons"][ref] = {
                    "position_rms": float(np.linalg.norm(d[:, :3]) / 24),
                    "momentum_l2": float(
                        np.linalg.norm(d[:, 3:]) / np.linalg.norm(states[ref][:, 3:])
                    ),
                }
            print(
                k,
                r["steps"],
                r["levels"][:1],
                r["comparisons"]["reference"],
                r["comparisons"]["buckets"],
            )
        require(
            records["opened"]["record"]["bins"] == records["buckets"]["record"]["bins"]
            and max(records["opened"]["comparisons"]["buckets"].values()) < 1e-10,
            "fully opened clock comparison",
        )
        require(all(len(l) >= 2 for l in records["quad"]["levels"]), "no sustained mixed intervals")
        release["clocks"] = records
    (args.archive / "report.json").write_text(json.dumps(release, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
