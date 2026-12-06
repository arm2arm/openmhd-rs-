"""Check both closed exact-cell sets and reduce the receiver's A-B-B-A timings."""

from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median


def main():
    root = Path.cwd()
    modes = ("baseline", "candidate", "candidate", "baseline")
    rows = [json.loads((root / f"timing-{i}.json").read_bytes()) for i in range(len(modes))]
    if [row["mode"] for row in rows] != list(modes):
        raise ValueError("the matched A-B-B-A ordering")
    def pin(path):
        body = path.read_bytes()
        return dict(bytes=len(body), sha256=sha256(body).hexdigest())
    for row in rows:
        if row["source"] != pin(root / row["mode"]/ "galaxy_geometry3_general_reference.py"):
            raise ValueError("comparison module identity")
    results = {}
    for step, n in enumerate((8, 64)):
        values = [row["cases"][step] for row in rows]
        fields = ("n", "owners", "catalogue", "incidences", "bytes", "sha256")
        proof = {f: values[0][f] for f in fields}
        if proof["n"] != n or any({f: v[f] for f in fields} != proof for v in values):
            raise ValueError("exact surface, support, volume or cell record changed")
        seconds = {mode: median(v["wall_seconds"] for v, m in zip(values, modes) if m == mode)
                   for mode in ("baseline", "candidate")}
        results[str(n)] = dict(**proof, medians=seconds,
                               relative_saving=1-seconds["candidate"]/seconds["baseline"])
    log_names = ("controls-baseline.log", "controls-candidate.log")
    with (root / "verification.json").open("x") as stream:
        json.dump(dict(schema="c02-exact-reference-edge-reuse-benchmark-v1", job=os.environ["SLURM_JOB_ID"],
                       exact_records_identical=True, timed_runs=rows, cases=results,
                       source=pin(root / "inputs.sha256"), controls={n:pin(root/n) for n in log_names}),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
