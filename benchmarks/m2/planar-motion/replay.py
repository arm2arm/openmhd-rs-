"""Recompute the planar diagnostic matrix from archived REANA cell traces."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

from compare import END, GAMMA, RHO_L, load, measure, require


def pressure_front(frame):
    """Independent post-run check using the outward pressure crossings.

    The star pressure follows from the isentropic side of the Riemann fan.
    Interpolate pressure at centroids at 10%, 50%, 90% of the jump above
    the ambient pressure. No exact shock or contact position enters the search.
    """
    x = frame[:, 4]
    p = frame[:, 7]
    crossings = []
    for fraction in (0.1, 0.5, 0.9):
        level = 0.1 + (RHO_L**GAMMA - 0.1) * fraction
        candidates = np.flatnonzero((x[:-1] > .5) & (p[:-1] >= level) & (p[1:] < level))
        require(len(candidates) > 0, "missing right pressure crossing")
        i = candidates[-1]
        weight = (p[i] - level) / (p[i] - p[i+1])
        crossings.append(x[i] + weight * (x[i+1] - x[i]))
    require(crossings[0] > crossings[1] > crossings[2], "pressure crossing order")
    return dict(pressure_midpoint=crossings[1], pressure_width=crossings[0]-crossings[2])


def diagnostic(folder):
    archive = json.loads((folder / "report.json").read_bytes())
    build = archive["builds"]["plane-build"]
    suite = archive["builds"]["suite-opt1"]
    require(build["source"] == suite["source"] and build["source"].startswith(folder.name),
            "build and workspace revisions differ")
    for record in (build, suite):
        require(all(c["status"] == 0 for c in record["commands"]), "failed build check")
    jobs, binaries, runtime = set(), set(), set()
    results, stopped = {}, {}
    for problem in END:
        for n in (16, 32, 64):
            initial = None
            for law in ("centroid", "fluid"):
                key = f"p-{problem}-{law}-{n}"
                failed = folder / (key + "-stop.json")
                entry = archive["cases"].get(key)
                require(failed.exists() == (entry is None), f"missing or duplicate outcome for {key}")
                if entry is None:
                    entry = json.loads(failed.read_bytes())
                    run = entry["report"]
                    trace = folder / (key + "-partial.gz")
                else:
                    run = entry["run"]
                    trace = folder / (key + ".gz")
                job = run["case"]
                require(job["source"] == build["source"] and job["parent"] == build["workflow"]
                        and job["n"] == n and job["problem"] == problem and job["motion"] == law
                        and job["threads"] == 4, "case or executable mismatch")
                jobs.add(entry["workflow"])
                binaries.add(job["binary_sha256"])
                runtime.add(job["math_sha256"])
                packed = trace.read_bytes()
                raw = gzip.decompress(packed)
                require(hashlib.sha256(packed).hexdigest() == run["compressed"]
                        and hashlib.sha256(raw).hexdigest() == run["raw"]
                        and len(raw.splitlines()) == run["rows"], "changed trace")
                start = raw.splitlines()[:n]
                require(initial is None or start == initial, "different initial gas or mesh")
                initial = start
                if failed.exists():
                    lines = [line for line in raw.splitlines() if line.startswith(b"audit ")]
                    require(entry["status"] == "failed" and run["status"] != 0
                            and len(lines) == int(lines[-1].split()[1]) == entry["last_accepted_step"]
                            and len(lines) < 8*n, "invalid failure receipt")
                    stopped[key] = dict(last_step=len(lines), error=run["stderr"].strip())
                    continue
                require(run["status"] == 0 and not run["stderr"], "nonzero case status")
                observed = measure(trace, problem, n)
                require(observed.keys() == entry["metrics"].keys() and all(
                    np.allclose(v, entry["metrics"][k], atol=1e-13, rtol=1e-12)
                    for k, v in observed.items()), "measurement mismatch")
                if problem == "sod":
                    frames, _ = load(trace, problem, n)
                    observed.update(pressure_front(frames[-1]))
                results[key] = observed
    require(len(jobs) == 12 and len(binaries) == len(runtime) == 1, "workflow or runtime inventory")
    require(results.keys() == archive["cases"].keys(), "unexpected extra cases")
    return dict(source=build["source"], complete=len(results), rejected=stopped, outcomes=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(diagnostic(args.archive), indent=2, allow_nan=False))
