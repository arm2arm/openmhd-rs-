"""Join the accepted face records to the original gas and particle trajectories."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import lzma
from pathlib import Path
import sys
import numpy as np

from launch import KEYS, SOURCE, sha

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"grid"))
from check_grid import DATA as GRID, PLATFORMS, read
from continuity import (CONTACT, DT, Mesh, check, cic, contact, endpoint, identity,
                        read_frame, records, require, values)
import gas
import particle

DATA = GRID.parents[1]/"m4_face_work"/SOURCE[:10]


def assemble(raw, ledger):
    # The complete native digest binds the chronology, even though the
    # archive stores only the additional lines for each distinct run.
    blocks = ledger.split(b"TRANSFERS ")
    require(len(blocks) == 5 and not blocks[0], "transfer sections")
    parts = raw.split(b"KDK ")
    require(len(parts) == 5, "kick sections")
    return parts[0]+b"".join(b"TRANSFERS "+x+b"KDK "+y
                             for x, y in zip(blocks[1:], parts[1:], strict=True))


def checkpoint_lines(raw, hashes):
    # Native restarts bind the executable and source. Restore the four
    # fingerprint-bearing lines for this build, retaining every physical
    # record byte for byte from the corresponding grid control.
    require(len(hashes) == len(set(hashes)) == 4, "checkpoint count")
    lines = raw.splitlines(keepends=True)
    positions = [i for i, line in enumerate(lines) if line.startswith(b"HASH ")]
    for i, digest in zip(positions, hashes, strict=True):
        require(len(digest) == 64 and bytes.fromhex(digest).hex() == digest, "digest")
        lines[i] = ("HASH ["+", ".join(digest[j:j+2] for j in range(0, 64, 2))+"]\n").encode()
    return b"".join(lines)


def inputs():
    saved = read()
    index = json.loads((DATA/"index.json").read_bytes())
    require(index["source"] == SOURCE and list(index["cases"]) == KEYS, "release")
    require(index["parent_index"] == sha((GRID/"index.json").read_bytes()), "grid source")
    for p in ("launch.py", "PLAN.md"):
        require(sha((HERE/p).read_bytes()) == index["scripts"][p], p)
    packed = (DATA/"traces.xz").read_bytes()
    require(sha(packed) == index["sha256"], "transfer archive")
    jobs = {}
    seen = {index["reana_release"]}
    with lzma.open(DATA/"traces.xz") as pack:
        for key in KEYS:
            rows = index["cases"][key]
            seen.add(rows["reana"]["workflow"])
            base = key.replace("replus", "plus")
            for p in PLATFORMS:
                row = rows[p]
                require(row["status"] == 0 and row["seconds"] > 0 and row["rss_kib"] > 0,
                        "execution receipt")
                parent = saved[base.replace("work-", "grid-"), p]
                raw = checkpoint_lines(parent, row["checkpoints"])
                if key != base:
                    ledger = jobs[base, p][1]
                    require(raw == jobs[base,p][0], "restart checkpoint changed")
                else:
                    name, system, size = pack.readline().decode().split()
                    require((name, system) == (key, p) and 0 < int(size) < 10**7, "ledger order")
                    ledger = pack.read(int(size))
                    require(len(ledger) == int(size), "truncated ledger")
                    jobs[key, p] = (raw, ledger)
                require(row["parent"] == sha(parent) and row["ledger"] == sha(ledger)
                        and row["trace"] == sha(assemble(raw, ledger)), "whole trace")
        require(not pack.read(1) and len(seen) == len(KEYS)+1, "trailing data or duplicate jobs")
    index = json.loads((CONTACT/"index.json").read_bytes())
    data = (CONTACT/"traces.json.gz").read_bytes()
    require(index["source"].startswith(CONTACT.name) and index["sha256"] == sha(data), "contacts")
    for name in ("contact.py", "../../topology-clocks/verify_gravity.py"):
        require(sha((HERE.parent/name).read_bytes()) == index["scripts"][name], name)
    archive = json.loads(gzip.decompress(data))
    for law in ("centroid", "volume"):
        for p in PLATFORMS:
            raw = archive[p][law].encode("ascii")
            row = index["cases"][law][p]
            require(row["trace"] == sha(raw) and row["status"] == 0, "contact trace")
            jobs["contact-"+law, p] = (raw, None)
    return jobs


def grid_frame(rows, mesh, u, label, tick, count):
    header = values(rows, "GRID", 10)
    check(header[1:]-np.r_[u, u*header[0], u*(tick*DT)], "grid origin")
    f, factors, e, diag = read_frame(mesh, rows, label, tick, count)
    g, p = f["gas"], f["dm"]
    g[:, :3] -= u*(tick*DT)
    g[:, 12] += 0.5*g[:, 8]*(u @ u)-g[:, 9:12] @ u
    g[:, 9:12] -= g[:, 8:9]*u
    p[:, 1:4] -= u*(tick*DT)
    p[:, 4:7] -= u
    return f, factors, e, diag


def lift(previous, current, edit):
    """Rebuild the continuous chart independently of the face key.

    A newly inserted generator inherits the farthest vertex of the
    largest-mass donor. Its wrapped position may be on the other side
    of the box before any time elapses.
    """
    src = previous["gas"]
    old = dict(zip(previous["ids"], src[:, :3], strict=True))
    for key, x in zip(current["ids"], current["gas"][:, :3], strict=True):
        if key in old:
            x += np.rint(old[key]-x)
            check(x-old[key], "unexpected generator displacement", 1e-12 if edit else 1e-4)
        else:
            require(edit, "new owner during hydro")
            parent = int(np.argmax(src[:, 8]))
            vertices = previous["triangles"][previous["owner"] == parent].reshape(-1, 3)
            radii = np.linalg.norm(vertices, axis=1)
            candidates = src[parent, :3]+vertices[radii >= radii.max()-1e-12]
            image = np.rint(candidates-x)
            hits = np.max(np.abs(candidates-x-image), axis=1) < 1e-12
            unique = np.unique(image[hits], axis=0)
            require(len(unique) == 1, "ambiguous split vertex")
            x += unique[0]


def measure(key, raw, ledger):
    windows = []
    if ledger is None:
        mesh, h = Mesh(8), contact.H
        snaps, legacy = records(raw, mesh)
        controls = []
        for f, label in zip(snaps, ("START", "CONTACT", "END"), strict=True):
            e, diag = f["energy"]
            if key == "contact-centroid":
                f = dict(f, rows=cic(mesh.n, gas.centroids(f)))
                e = legacy[label][0][13]
            else:
                f["active"] = {"a":np.r_[f["gas"][:, 19:22], f["dm"][:, 7:10]]}
            controls.append((f, np.ones(mesh.n**3), e, diag))
        windows = [(a, b, None) for a, b in zip(controls[:-1], controls[1:], strict=True)]
    else:
        _, mode, n = key.split("-")
        mesh, h = Mesh(int(n)), DT
        u = np.array([1., -0.5, 0.25])*{"plus":1, "minus":-1}.get(mode, 0)
        rows = iter(raw.decode("ascii").splitlines())
        lines = iter(ledger.decode("ascii").splitlines())
        previous = grid_frame(rows, mesh, u, "START", 0, 64)[0]
        for i in range(4):
            count = 64 if mode == "fixed" else 65-i % 2
            start = grid_frame(rows, mesh, u, "EDIT", i, count)
            lift(previous, start[0], True)
            flow = gas.transfers(lines, start[0]["ids"], i, u, mode == "equal")
            report = values(rows, "KDK", 7)
            require((report[1] == 0) == (mode == "equal"), "clock comparison")
            end = grid_frame(rows, mesh, u, "END", i+1, count)
            lift(start[0], end[0], False)
            previous = end[0]
            require(next(rows).startswith("HASH "), "checkpoint")
            windows.append((start, end, flow))
        require(not list(lines) and not list(rows), "extra records")

    result = []
    for start, end, flow in windows:
        a, b = endpoint(mesh, *start, h/2), endpoint(mesh, *end, -h/2)
        budget = identity(mesh, a, b, h)["terms"]
        record = {"particle":particle.measure(mesh, a, b, start[0]["dm"], end[0]["dm"],
                                              h, budget["particle_residual"])}
        if flow is not None:
            record["gas"] = gas.audit(flow, start[0], end[0], a, b, h, budget["gas_residual"])
        result.append(record)
    return result


def compare(x, y):
    if isinstance(x, dict):
        require(x.keys() == y.keys(), "diagnostics")
        return max(compare(v, y[k]) for k, v in x.items())
    if isinstance(x, list):
        return max(compare(a, b) for a, b in zip(x, y, strict=True))
    if isinstance(x, int):
        require(x == y, "counts")
    return check(x-y, "comparison")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 19))
    args = parser.parse_args()
    particle.check_rule()
    jobs = inputs()
    require(len(jobs) == 18, "incomplete inputs")
    with ProcessPoolExecutor(args.workers) as pool:
        tasks = {k:pool.submit(measure, k[0], *args) for k, args in jobs.items()}
        scores = {key:{p:tasks[key, p].result() for p in PLATFORMS}
                  for key in sorted({k for k, _ in jobs})}
    for key, paths in scores.items():
        paths["platform_error"] = compare(*(paths[p] for p in PLATFORMS))
        if key in ("work-plus-8", "work-minus-8"):
            paths["boost_error"] = max(compare(paths[p], scores["work-mixed-8"][p])
                                       for p in PLATFORMS)
    print(json.dumps(scores, allow_nan=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
