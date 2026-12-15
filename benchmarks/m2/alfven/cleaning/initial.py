"""Replay the original W1–9 streams without assuming a fabricated W1 parent."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from archive import BUILDS
from early import STRICT, check_state
from prefix import FINGERPRINT
from replay import identity, require, sha, stream_hashes


RECORDER = FINGERPRINT, BUILDS["current"][4]
PROFILE = "metric-event-split-resolved-limiters-"


def arguments(case, label):
    n = case["window"]
    wave, boost = label.split("-")
    require(wave in ("standing", "travelling") and boost in ("0", "1", "2")
            and type(n) is int and 1 <= n <= 9
            and (case["parent"] is None) == (n == 1), "strict window or incoming link")
    mode = "checkpoint" if n == 1 else "resume"
    inputs = [] if n == 1 else ["parent.bin"]
    return [PROFILE+mode, wave, "catalog.txt", "4", "128", "8", boost, *inputs, "checkpoint.bin"]


def check_replay(original, digest, candidate):
    """Both sealed byte streams must match outside the build identities and trailer."""
    check_state(original, digest, STRICT)
    require(identity(candidate) == RECORDER and candidate[:64] == original[:64]
            and candidate[96:104] == original[96:104] and candidate[136:-32] == original[136:-32],
            "recorder changed physical state")
    return sha(candidate)


def links(stream, case, parent, endpoint):
    if case["window"] == 1:
        require(parent is None and case["parent"] is None, "W1 must start from the catalogue")
        return stream_hashes(stream, dict(case, parent="-"), "-", endpoint)
    require(2 <= case["window"] <= 9 and parent and case["parent"], "strict parent")
    return stream_hashes(stream, case, parent, endpoint)


def compare(output, case, label):
    arguments(case, label)
    require(sha((output/"catalog.txt").read_bytes()) == case["catalog"], "registered catalogue")
    original, start = output/"original.bin", output/"parent.bin"
    parent = None
    if case["window"] == 1:
        require(not original.exists() and not start.exists(), "unexpected W1 checkpoint")
    else:
        parent = check_replay(original.read_bytes(), case["parent"], start.read_bytes())
    endpoint = check_replay((output/"terminal.bin").read_bytes(), case["checkpoint"],
                            (output/"checkpoint.bin").read_bytes())
    with (output/"native.raw").open("rb") as stream:
        raw, comparison = links(stream, case, parent, endpoint)
    require(comparison == case["native"], "strict accepted trajectory differs")
    predictor = output/"predictors.txt"
    require(predictor.stat().st_size > 0, "missing predictor samples")
    return dict(binary=RECORDER[1], fingerprint=RECORDER[0], parent=parent, checkpoint=endpoint,
                native=raw, comparison_native=comparison, comparison_checkpoint=case["checkpoint"],
                predictors=sha(predictor.read_bytes()))


def replay(driver, cases, label, inputs, terminal, output):
    case = json.loads(cases.read_bytes())[label]
    args = arguments(case, label)
    driver = driver.resolve(strict=True)
    require(sha(driver.read_bytes()) == RECORDER[1], "different recorder")
    catalog = (inputs/"catalog.txt").read_bytes()
    require(sha(catalog) == case["catalog"], "different input catalogue")
    original = terminal.read_bytes()
    check_state(original, case["checkpoint"], STRICT)
    output.mkdir()
    (output/"catalog.txt").write_bytes(catalog)
    (output/"terminal.bin").write_bytes(original)
    if case["window"] == 1:
        require(not (inputs/"parent.bin").exists(), "unexpected W1 input")
    else:
        opening = (inputs/"parent.bin").read_bytes()
        check_state(opening, case["parent"], STRICT)
        (output/"original.bin").write_bytes(opening)
        subprocess.run([driver, "migrate-rounded-chart-checkpoint", "original.bin",
                        case["parent"], *STRICT, "parent.bin"], cwd=output, check=True)
        check_replay(opening, case["parent"], (output/"parent.bin").read_bytes())
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPENMHD_")}
    env.update(RAYON_NUM_THREADS="4", OPENMHD_B01_PREDICTORS="predictors.txt",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    start = time.monotonic()
    with (output/"native.raw").open("xb") as stream:
        subprocess.run([driver, *args], cwd=output, env=env, stdout=stream, check=True)
    seconds = time.monotonic() - start
    hashes = compare(output, case, label)
    record = dict(name=label, hashes=hashes, matched=True, seconds=seconds, job=os.environ["SLURM_JOB_ID"])
    with (output/"receipt.json").open("x") as stream:
        json.dump(record, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("driver", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("label")
    cli.add_argument("inputs", type=Path)
    cli.add_argument("terminal", type=Path)
    cli.add_argument("output", type=Path)
    replay(**vars(cli.parse_args()))
