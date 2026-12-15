"""Join the two cleaning fits, S9 traces and canonical checkpoints from W10 to W35."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from archive import BUILDS, DEFAULT, check, check_ordered
from chain import LABELS, measure_window, summary
from early import END, manifest
from origin_archive import SIZE, review_paths
from replay import BINARY, SOURCE, identity, require, sha


FIRST = 10
FINGERPRINT = "2e23a4e4554d736670ad2b363426af73d7560969b8bbf50a395dd386bfbdfe87"


def recorder_digest(original, expected):
    """Hash the comparison stream only. No replacement checkpoint is emitted."""
    require(sha(original) == expected and identity(original) == (SOURCE, BINARY), "wrong source state")
    return recorder_signature(original)


def recorder_signature(original):
    """Hash the recorder fields after the caller has checked the original state and family."""
    digest = hashlib.sha256()
    for part in (original[:64], bytes.fromhex(FINGERPRINT), original[96:104],
                 bytes.fromhex(BUILDS["current"][4]), original[136:-32]):
        digest.update(part)
    digest.update(digest.digest())
    return digest.hexdigest()


def scalar_folders(sources, through):
    """Reuse the original packets of each earlier segment, exactly once."""
    folders = {}
    for root in sources:
        first = FIRST + len(folders)
        numbers = [n for n in range(FIRST, through+1) if (root/str(n)).is_dir()]
        require(numbers and numbers == list(range(first, first+len(numbers))),
                "missing, overlapping or reordered scalar segment")
        folders.update((n, root/str(n)) for n in numbers)
    require(through in folders, "incomplete scalar history")
    return folders


def measure(scalar, origins, through, previous=()):
    require(type(through) is int and FIRST <= through < END, "early rounded segment only")
    cases, frames = manifest()
    anchor = check(DEFAULT)
    check_ordered(DEFAULT, anchor)
    jobs = {row["job"] for rows in cases.values() for row in rows.values()}
    jobs.update(run["job"] for frame in anchor["frames"].values() for run in frame["runs"].values())
    paths = [(n, cases[n], frames) for n in range(FIRST, through+1)]
    folders = scalar_folders([*previous, scalar], through)
    checkpoints = {}
    for label in LABELS:
        raw = gzip.decompress((origins/(label+".bin.gz")).read_bytes())
        require(len(raw) == SIZE*(len(paths)+1), "state coverage")
        inputs = [cases[FIRST][label]["parent"]] + [row[label]["checkpoint"] for _, row, _ in paths]
        checkpoints[label] = [recorder_digest(raw[i*SIZE:(i+1)*SIZE], expected)
                              for i, expected in enumerate(inputs)]
    parents = {label: row[0] for label, row in checkpoints.items()}
    windows = {}
    for i, (n, data, _) in enumerate(paths, 1):
        windows[str(n)] = measure_window(folders[n], n, data, frames, parents, jobs)
        require(all(parents[k] == row[i] for k, row in checkpoints.items()), "recorder checkpoint mismatch")
    if through == END-1:
        require(all(parents[k] == anchor["frames"][k]["runs"]["current"]["hashes"]["parent"]
                    for k in LABELS), "recorder W35 to W36 gap")
    result = summary(windows, through, FIRST)
    positions = review_paths(origins, folders, paths, FIRST-1, through)
    require(positions["intervals"] == result["intervals"], "scalar and origin coverage")
    return dict(schema="m2c-b01-earlier-rounded-v1", joins_w36=through == END-1,
                full_period=False, scalar=result, origins=positions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scalar", type=Path)
    cli.add_argument("origins", type=Path)
    cli.add_argument("through", type=int)
    cli.add_argument("decision", type=Path)
    cli.add_argument("--previous", action="append", type=Path, default=[],
                     help="earlier scalar directory, repeat oldest first")
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = measure(args.scalar, args.origins, args.through, args.previous)
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    if args.record:
        with args.decision.open("xb") as file:
            file.write(raw)
    require(raw == args.decision.read_bytes(), "changed earlier rounded review")
    print(result["scalar"]["intervals"], "intervals", result["origins"]["endpoints"], "endpoints")
