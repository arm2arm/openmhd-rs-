"""Replay both paths and their controls from the two immutable volume archives."""
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import re
import numpy as np
from sample import Mesh, peak, require
from run_contact import CASES
from verify_archive import HERE, PLATFORMS, REFERENCE, close, read_archive, sha
# Last, because it puts a folder with another review.py and verify_archive.py first.
from contact import compare, records

DATA = REFERENCE.parent/"4fe11a1392"
PRIOR = REFERENCE.parents[1]/"m4_contact_gravity/6f7901a721/traces.json.gz"
RETAINED = REFERENCE.parents[1]/"m4_adaptation/779654b2bd/mixed.gz"


def checkpoint(line):
    return re.fullmatch(rb"HASH \[(?:[0-9a-f]{2}, ){31}[0-9a-f]{2}\]\n", line)


def restore(data, updates):
    lines = data.splitlines(keepends=True)
    offsets = [i for i, row in enumerate(lines) if checkpoint(row)]
    require(len(offsets) == len(updates) == len(set(updates)) == 4, "checkpoint count")
    for i, line in zip(offsets, updates):
        require(checkpoint(line.encode("ascii")), "invalid checkpoint")
        lines[i] = line.encode("ascii")
    return b"".join(lines)


def retained_error(raw, prior):
    rows = raw.splitlines(keepends=True)
    old = prior.splitlines(keepends=True)
    require(len(old) == len(rows) == 17, "retained records")
    error = 0.
    for a, b in zip(rows, old):
        if checkpoint(b):
            require(checkpoint(a), "retained checkpoint")
            continue
        i = 3 if a.startswith(b"KDK ") else 4
        x, y = a.split(), b.split()
        require(x[:i] == y[:i] and len(x) == len(y), "retained clocks")
        err = peak(np.array(x[i:], float)-np.array(y[i:], float))
        require(err <= 1e-10, "retained state changed")
        error = max(error, err)
    return error


def matched(left, right):
    (a, x), (b, y) = (records(raw, Mesh(8)) for raw in (left, right))
    diffs = []
    for u, v in zip(a, b):
        require(u["ids"] == v["ids"] and u["bound"] == v["bound"], "cross-platform owners")
        require(np.array_equal(u["owner"], v["owner"]), "cross-platform triangles")
        diffs.extend(peak(u[k]-v[k]) for k in ("gas", "dm", "rows", "energy", "triangles"))
    for k in ("START", "CONTACT", "END", "CELL", "DM", "HISTORY", "WINDOW"):
        diffs.append(peak(np.array(x[k])-y[k]))
    require(all(d <= 1e-10 for d in diffs), "cross-platform contact")
    return max(diffs)


def verify():
    index = json.loads((DATA/"index.json").read_bytes())
    require(index["source"].startswith(DATA.name) and index["cases"].keys() == CASES.keys(),
            "release or case set")
    for k, digest in index["scripts"].items():
        require(sha((HERE/k).read_bytes()) == digest, k)
    for path, key in [(PRIOR, "baseline"), (RETAINED, "retained"), (DATA/"traces.json.gz", "sha256")]:
        require(sha(path.read_bytes()) == index[key], key)
    traces = json.loads(gzip.decompress((DATA/"traces.json.gz").read_bytes()))
    controls = json.loads(gzip.decompress(PRIOR.read_bytes()))
    reference = read_archive(REFERENCE)
    workflows = {index["reana_release"]}
    inputs = []
    for platform, control in zip(PLATFORMS, ("newton", "reana")):
        data = traces[platform]
        direct = restore(reference["mixed-8", platform][0], data["checkpoint_lines"])
        for k, args in CASES.items():
            row = index["cases"][k][platform]
            raw = direct if k in ("mixed", "resume") else data[k].encode("ascii")
            require(row["trace"] == sha(raw) and row["status"] == 0 and row["args"] == args, k)
            runner = index["scripts"]["run_contact.py"]
            if platform == "reana":
                workflows.add(row["workflow"])
            elif k in ("volume", "centroid"):
                before = index["repeated"][k]
                require(before["trace"] == sha(raw) and before["solver_status"] == 0
                        and not before["wrapper_passed"], "wrapper rerun")
            else:
                runner = index["initial_runner"]
            require(row["runner"] == runner, "runner")
        error = retained_error(data["retained"].encode(), gzip.decompress(RETAINED.read_bytes()))
        print(platform, "retained control", error)
        inputs.append((data["centroid"].encode(), data["volume"].encode(), controls[control]["mixed"]))
    require(len(workflows) == 6, "independent workflows")
    with ProcessPoolExecutor(2) as pool:
        results = [pool.submit(compare, *args) for args in inputs]
        slurm, reana = [job.result() for job in results]
    require(close(index["slurm_report"], slurm), "independent Slurm report")
    for i, k in enumerate(("centroid", "volume")):
        print(k, "cross-platform", matched(inputs[0][i], inputs[1][i]))
        for result in (slurm, reana):
            print(k, result[k]["relative"], "max residual", max(result[k]["errors"].values()))
        # A synchronized checkpoint includes the particular release binary.
        for r in (slurm, reana):
            del r[k]["checkpoint"]
        require(close(slurm[k], reana[k]), k)
    print("centroid baseline", slurm["control_max"], reana["control_max"])
    print("Verified both contact trajectories and all ten run digests")


if __name__ == "__main__":
    verify()
