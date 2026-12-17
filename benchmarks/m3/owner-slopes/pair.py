"""Run a registered MPICH timing pair on a single allocation, sequentially."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

from case import sha


def fingerprint(rows):
    # All rank-local science and delivery counters. Exclude clocks of the host.
    tags = ("LIMITED ", "OPENLIMITED ", "SAMPLES ", "OPENSAMPLES ",
            "REUSEFITS ", "FITS ", "LINEAR ", "MOMENTS ", "INPUTS ")
    payload = [[r["trace"], [l for l in r["diagnostics"] if l.startswith(tags)]]
               for r in rows]
    return sha(json.dumps(payload, separators=(",", ":"), allow_nan=False).encode())


def main():
    job = json.loads(Path("pair.json").read_bytes())
    if sha(Path("case.py").read_bytes()) != job["case"]["runner"]:
        raise ValueError("driver changed")
    result = []
    order = ("control", "restart")
    if job["pair"] in (2, 3):
        order = order[::-1]
    for mode in order:
        path = Path(mode)
        path.mkdir()
        spec = dict(job["case"], mode=mode)
        for file in ("case.py", "mpi_runtime.py", "pending.gz",
                     *(f"binary-{i}" for i in range(spec["parts"]))):
            shutil.copyfile(file, path/file)
        (path/"case.json").write_text(json.dumps(spec))
        subprocess.run([sys.executable, "-B", "case.py"], cwd=path, check=True, timeout=1100)
        data = json.loads((path/"receipt.json").read_bytes())
        stamp = fingerprint(data["ranks"])
        native = gzip.decompress((path/"native.gz").read_bytes())
        if (spec != data["case"] or stamp != job["science"][mode]
                or sha(native) != data["checkpoint"] or sha(native) != job["serial"]):
            raise ValueError("paired result differs from the accepted run")
        cost = [l for r in data["ranks"] for l in r["diagnostics"] if l.startswith("COST ")]
        result.append(dict(mode=mode, checkpoint=sha(native), stamp=stamp, cost=cost))
    Path("timing.json").write_text(json.dumps(dict(job=job, results=result), allow_nan=False))


if __name__ == "__main__":
    main()
