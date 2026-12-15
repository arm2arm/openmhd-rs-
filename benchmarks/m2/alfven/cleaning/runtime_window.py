"""Record a fresh B01 checkpoint or resume it with exactly the same executable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from replay import identity, require, sha


CATALOG = "f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3"
LABELS = ("travelling-0", "standing-2")
METHOD = "metric-event-split-resolved-limiters-"


def scan(lines, window, parent, endpoint):
    """Hash the unmodified stream. Check the event clock, two stages and both links."""
    require(window in (1, 2) and (parent == "-") == (window == 1), "window and parent")
    raw = hashlib.sha256()
    size = 0
    count = 0
    snapshots = 0
    tick = 0
    total = None
    expected = b"SNAPSHOT"
    for line in lines:
        require(expected != b"EOF", "extra output")
        raw.update(line)
        size += len(line)
        if not line.startswith((b"EVENT_WINDOW_", b"CLOCK ", b"EVENT_STEP ", b"EVENT_STAGE ",
                                b"SNAPSHOT ", b"EVENT_CHECKPOINT ")):
            continue
        row = line.split()
        require(row[0] == expected, "event order")
        if expected == b"SNAPSHOT":
            require(row[1:3] == [str(count).encode(), b"512"], "snapshot")
            snapshots += 1
            if count == 0:
                expected = b"EVENT_WINDOW_BEGIN"
            else:
                expected = b"EVENT_WINDOW_END" if count == total else b"EVENT_STEP"
        elif expected == b"EVENT_WINDOW_BEGIN":
            require(line == f"EVENT_WINDOW_BEGIN {window} {parent}\n".encode(), "window start")
            expected = b"CLOCK"
        elif expected == b"CLOCK":
            require(row[1:3] == [b"20", b"1048576"], "clock")
            expected = b"EVENT_STEP"
        elif expected == b"EVENT_STEP":
            if total is None:
                total = int(row[3])
            require(total >= 256 and int(row[3]) == total and row[4:6] == [b"20", b"1048576"]
                    and int(row[6]) == tick < int(row[7]) <= 1048576, "step clock")
            tick = int(row[7])
            count += 1
            stage = b"predictor"
            expected = b"EVENT_STAGE"
        elif expected == b"EVENT_STAGE":
            require(row[1] == stage and int(row[2]) > 0, "Heun stage")
            if stage == b"predictor":
                stage = b"corrector"
            else:
                expected = b"SNAPSHOT"
        elif expected == b"EVENT_WINDOW_END":
            require(count == total and tick == 1048576 and snapshots == count + 1
                    and row[1:3] == [str(count).encode(), b"1048576"], "incomplete window")
            expected = b"EVENT_CHECKPOINT"
        else:
            require(line == f"EVENT_CHECKPOINT {window} 82500 {endpoint}\n".encode(), "terminal link")
            expected = b"EOF"
    require(expected == b"EOF", "missing endpoint")
    return dict(raw=raw.hexdigest(), bytes=size, intervals=count, snapshots=snapshots, ticks=tick)


def restore(driver, folder, path, binary, env):
    """Use the existing checked rebuild. Require the exact same sealed bytes."""
    state = (folder/path).read_bytes()
    source, executable = identity(state)
    require(binary == executable, "executable differs")
    output = "rebuilt-" + path
    subprocess.run([driver, "migrate-rounded-chart-checkpoint", path, sha(state), source,
                    executable, output], cwd=folder, env=env, check=True, timeout=180)
    require((folder/output).read_bytes() == state, "checkpoint did not round-trip")
    return source


def run(driver, binary, catalog, label, dest, parent=None, parent_sha=None):
    require(label in LABELS, "unregistered frame")
    require((parent is None) == (parent_sha is None), "parent and expected digest required together")
    driver = driver.resolve(strict=True)
    require(sha(driver.read_bytes()) == binary, "executable digest")
    inputs = catalog.read_bytes()
    require(sha(inputs) == CATALOG, "catalogue")
    wave, boost = label.split("-")
    window = 1 if parent is None else 2
    mode = "checkpoint" if window == 1 else "resume"
    args = [METHOD + mode, wave, "catalog.txt", "4", "128", "8", boost]
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPENMHD_")}
    env.update(RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        (folder/"catalog.txt").write_bytes(inputs)
        if parent is not None:
            data = parent.read_bytes()
            require(sha(data) == parent_sha, "unregistered parent")
            (folder/"parent.bin").write_bytes(data)
            fingerprint = restore(driver, folder, "parent.bin", binary, env)
            args.append("parent.bin")
        args.append("checkpoint.bin")
        with (folder/"native.raw").open("xb") as stream:
            subprocess.run([driver, *args], cwd=folder, env=env, check=True, stdout=stream, timeout=6000)
        state = (folder/"checkpoint.bin").read_bytes()
        source = restore(driver, folder, "checkpoint.bin", binary, env)
        if parent is not None:
            require(fingerprint == source, "source changed on restart")
        with (folder/"native.raw").open("rb") as stream:
            receipt = scan(stream, window, parent_sha or "-", sha(state))
        require(sha(driver.read_bytes()) == binary, "executable changed")
        receipt.update(window=window, label=label, binary=binary, fingerprint=source, args=args,
                       parent=parent_sha or "-", checkpoint=sha(state), catalog=CATALOG)
        dest.mkdir()
        (dest/"checkpoint.bin").write_bytes(state)
        (dest/"report.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        print(label, window, receipt["intervals"], receipt["raw"], receipt["checkpoint"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("driver", type=Path)
    cli.add_argument("binary")
    cli.add_argument("catalog", type=Path)
    cli.add_argument("label", choices=LABELS)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--parent", type=Path)
    cli.add_argument("--parent-sha")
    run(**vars(cli.parse_args()))
