"""Run the two registered short C02 target comparisons without stepping."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


MODE = "induction-target-analytic-field-v1"
PROGRAM = Path("target/release/examples/m2c-alfven")
THREADS = 2
LIMIT = 115


def pin(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    if Path("build-pinned.returncode").read_text().strip() != "0":
        raise RuntimeError("The pinned build and exact unit test must pass")
    expected_hash, reported_program = Path("build-pinned.stdout").read_text().splitlines()[-1].split()
    program = pin(PROGRAM)
    if reported_program != str(PROGRAM) or expected_hash != program["sha256"]:
        raise RuntimeError("Wrong executable for the pinned build")
    revision = Path("source-commit.txt").read_text().strip()
    root = Path("matched-inputs")
    registration = json.loads((root / "registration.json").read_bytes())
    if registration["case"] != {"mesh": "jitter", "n": 16, "wave": "standing"} or registration["threads"] != THREADS:
        raise RuntimeError("Wrong matched catalog registration")
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < THREADS:
        raise RuntimeError("The short diagnostic requires two CPUs")
    os.sched_setaffinity(0, set(cpus[:THREADS]))
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               RAYON_NUM_THREADS=str(THREADS))

    output = Path("target-observations")
    output.mkdir()
    for motion in ("fixed", "rigid"):
        catalog = root / motion / "catalog.txt"
        catalog_pin = pin(catalog)
        if catalog_pin != registration["origins"][motion]["catalog"]:
            raise RuntimeError(f"Unmatched {motion} catalog")
        target = output / motion
        target.mkdir()
        raw, error = target / "stdout.raw", target / "stderr.txt"
        args = [str(PROGRAM), MODE, "standing", str(catalog), str(THREADS)]
        started = time.monotonic()
        returncode = None
        timed_out = False
        with raw.open("xb") as out, error.open("xb") as err:
            try:
                returncode = subprocess.run(args, stdout=out, stderr=err, timeout=LIMIT, env=env).returncode
            except subprocess.TimeoutExpired:
                timed_out = True
        elapsed = time.monotonic() - started
        record = {"source_commit": revision, "program": program, "catalog": catalog_pin,
                  "motion": motion, "arguments": args, "threads": THREADS, "timeout_seconds": LIMIT,
                  "seconds": elapsed, "returncode": returncode, "timed_out": timed_out,
                  "stdout": pin(raw), "stderr": pin(error)}
        (target / "receipt.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
        print(motion, returncode, round(elapsed, 2), record["stdout"]["sha256"], flush=True)
        if returncode != 0:
            raise RuntimeError(f"The {motion} diagnostic did not finish")


if __name__ == "__main__":
    main()
