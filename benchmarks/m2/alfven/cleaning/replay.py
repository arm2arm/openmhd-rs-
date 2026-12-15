"""Repeat one registered B01 window with the opt-in predictor output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import time

SOURCE = "42c930485ee33bb9f0a09596c07b6009b9ffa1c9d89be0c445caee7cfacfdc9e"
BINARY = "0cbf43c2a400208771bce66d53afd7927649a81efd4ef41d02210833beee7e3d"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def identity(body):
    require(len(body) == 82500 and body[:16] == b"OPENMHD-RESTART\0"
            and struct.unpack_from("<QQ", body, 16) == (0x4d3243330000000e, len(body) - 64)
            and body[56:64] == body[96:104] == struct.pack("<Q", 32)
            and hashlib.sha256(body[:-32]).digest() == body[-32:], "checkpoint envelope")
    return body[64:96].hex(), body[104:136].hex()


def comparison_digest(body, original):
    """Only for comparison. No checkpoint is emitted."""
    require(identity(original) == (SOURCE, BINARY), "unregistered original build")
    identity(body)
    data = body[:64] + original[64:96] + body[96:104] + original[104:136] + body[136:-32]
    return sha(data + hashlib.sha256(data).digest())


def stream_hashes(stream, case, parent, endpoint):
    raw = hashlib.sha256()
    comparison = hashlib.sha256()
    # The original window-36 manifest predates explicit window numbers.
    window = case.get("window", 36)
    require(type(window) is int and 1 <= window <= 128, "invalid registered window")
    tags = [(f"EVENT_WINDOW_BEGIN {window} ".encode(), parent, case["parent"]),
            (f"EVENT_CHECKPOINT {window} 82500 ".encode(), endpoint, case["checkpoint"])]
    seen = 0
    for line in stream:
        raw.update(line)
        if line.startswith((b"EVENT_WINDOW_BEGIN ", b"EVENT_CHECKPOINT ")):
            require(seen < 2, "extra checkpoint record")
            tag, actual, reference = tags[seen]
            require(line == tag + actual.encode() + b"\n", "checkpoint link")
            line = tag + reference.encode() + b"\n"
            seen += 1
        comparison.update(line)
    require(seen == 2, "missing checkpoint record")
    return raw.hexdigest(), comparison.hexdigest()


def compare(directory, case, binary):
    original = (directory / "original.bin").read_bytes()
    parent = (directory / "parent.bin").read_bytes()
    endpoint = (directory / "checkpoint.bin").read_bytes()
    require(sha(original) == case["parent"] == comparison_digest(parent, original),
            "different opening state")
    require(identity(endpoint) == identity(parent) and identity(parent)[1] == binary,
            "changed executable or source")
    parent_sha, endpoint_sha = sha(parent), sha(endpoint)
    with (directory / "native.raw").open("rb") as stream:
        raw, comparison = stream_hashes(stream, case, parent_sha, endpoint_sha)
    return dict(binary=binary, fingerprint=identity(parent)[0], parent=parent_sha,
                checkpoint=endpoint_sha, native=raw, comparison_native=comparison,
                comparison_checkpoint=comparison_digest(endpoint, original),
                predictors=sha((directory / "predictors.txt").read_bytes()))


def replay(driver, cases, name, inputs, output):
    case = json.loads(cases.read_text())[name]
    wave, boost = name.split("-")
    driver = driver.resolve(strict=True)
    binary = sha(driver.read_bytes())
    original = (inputs / "parent.bin").read_bytes()
    catalog = (inputs / "catalog.txt").read_bytes()
    require(sha(original) == case["parent"] and identity(original) == (SOURCE, BINARY)
            and sha(catalog) == case["catalog"], "registered B01 inputs")
    output.mkdir()
    (output / "original.bin").write_bytes(original)
    (output / "catalog.txt").write_bytes(catalog)
    subprocess.run([driver, "migrate-rounded-chart-checkpoint", "original.bin",
                    case["parent"], SOURCE, BINARY, "parent.bin"], cwd=output, check=True)
    parent = (output / "parent.bin").read_bytes()
    require(identity(parent)[1] == binary
            and comparison_digest(parent, original) == case["parent"], "migration")
    args = ["metric-event-split-resolved-limiters-resume", wave, "catalog.txt",
            "4", "128", "8", boost, "parent.bin", "checkpoint.bin"]
    start = time.monotonic()
    with (output / "native.raw").open("xb") as stream:
        subprocess.run([driver, *args], cwd=output, stdout=stream, check=True,
                       env=dict(os.environ, OPENMHD_B01_PREDICTORS="predictors.txt",
                                RAYON_NUM_THREADS="4"))
    elapsed = time.monotonic() - start
    hashes = compare(output, case, binary)
    matched = all(hashes["comparison_" + k] == case[k] for k in ("checkpoint", "native"))
    record = dict(name=name, hashes=hashes, matched=matched, seconds=elapsed,
                  job=os.environ.get("SLURM_JOB_ID"))
    (output / "receipt.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    require(matched, "trajectory differs from the original release")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("driver", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("name")
    cli.add_argument("inputs", type=Path)
    cli.add_argument("output", type=Path)
    replay(**vars(cli.parse_args()))
