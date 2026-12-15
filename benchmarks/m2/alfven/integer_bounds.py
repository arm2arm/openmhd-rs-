"""Compare exact-clipping release binaries on a single registered wave step."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

CATALOG = "f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3"
ORDER = ("base", "candidate", "candidate", "base") * 2
MODE = "metric-event-split-resolved-limiters-step"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(base, candidate, catalog, wave, boost, output):
    if sha(catalog.read_bytes()) != CATALOG:
        raise ValueError("unregistered B01 catalogue")
    binaries = {"base": base.resolve(), "candidate": candidate.resolve()}
    args = [MODE, wave, "catalog.txt", "4", "128", "8", str(boost)]
    rows = []
    results = dict(catalog=CATALOG, args=args, trials=rows, passed=False,
                   binaries={k: sha(path.read_bytes()) for k, path in binaries.items()})
    environment = dict(os.environ, RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1",
                       MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    for name in list(environment):
        if name.startswith("OPENMHD_"):
            del environment[name]
    with output.open("x") as record, tempfile.TemporaryDirectory() as work:
        (Path(work)/"catalog.txt").write_bytes(catalog.read_bytes())
        expected = None
        try:
            for name in ORDER:
                raw = Path(work)/"result.raw"
                with raw.open("wb") as stream:
                    start = time.monotonic_ns()
                    child = subprocess.run([binaries[name], *args], env=environment, cwd=work,
                                           stdout=stream, stderr=subprocess.PIPE, timeout=600)
                    seconds = (time.monotonic_ns() - start) * 1.e-9
                data = raw.read_bytes()
                counts = {key: data.count(b"\n"+key.encode()+b" ") + int(data.startswith(key.encode()+b" "))
                          for key in ("EVENT_STEP", "EVENT_STAGE predictor", "EVENT_STAGE corrector")}
                rows.append(dict(build=name, seconds=seconds, status=child.returncode,
                                 size=len(data), sha256=sha(data), counts=counts))
                if child.returncode != 0:
                    raise RuntimeError(f"{name} returned {child.returncode}")
                if not all(n == 1 for n in counts.values()):
                    raise ValueError("incomplete or repeated step")
                if expected is None:
                    expected = data
                elif data != expected:
                    raise ValueError("different native step")
            medians = {k: statistics.median(r["seconds"] for r in rows if r["build"] == k)
                       for k in binaries}
            results.update(medians=medians, ratio=medians["candidate"]/medians["base"], passed=True)
        finally:
            json.dump(results, record, indent=2, sort_keys=True, allow_nan=False)
            record.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("catalog", type=Path)
    cli.add_argument("wave", choices=["standing", "travelling"])
    cli.add_argument("boost", choices=[0, 2], type=int)
    cli.add_argument("output", type=Path)
    measure(**vars(cli.parse_args()))
