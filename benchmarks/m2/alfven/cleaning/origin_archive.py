"""Join the compact S9 histories to original clocks and sealed B01 checkpoints."""
import argparse
import gzip
import json
from pathlib import Path

from archive import DEFAULT
from chain import LABELS, manifest, measure, series
from origin import audit, checkpoint
from replay import require, sha


SIZE = 82500
DEFAULT_SCALAR = DEFAULT.parent/"b01-cleaning-w40-20261215"


def collect(source, root, after, through):
    root.mkdir(exist_ok=False)
    for label in LABELS:
        checkpoints, histories = [], []
        for n in range(after+1, through+1):
            folder = source/str(n)/label
            opening = (folder/"opening.bin").read_bytes()
            if not checkpoints:
                checkpoints.append(opening)
            require(opening == checkpoints[-1], "different checkpoint on resumption")
            checkpoints.append((folder/"terminal.bin").read_bytes())
            histories.append(json.loads(gzip.decompress((folder/"means.json.gz").read_bytes())))
        data = json.dumps(histories, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
        (root/(label+".json.gz")).write_bytes(gzip.compress(data, mtime=0))
        (root/(label+".bin.gz")).write_bytes(gzip.compress(b"".join(checkpoints), mtime=0))


def read_series(root, label, count, pins):
    def load(suffix):
        name = label+suffix
        data = (root/name).read_bytes()
        pins[name] = sha(data)
        return gzip.decompress(data)

    raw = load(".bin.gz")
    rows = json.loads(load(".json.gz"))
    require(len(raw) == (count+1)*SIZE and len(rows) == count, "complete checkpoint and mean series")
    return [raw[i:i+SIZE] for i in range(0, len(raw), SIZE)], rows


def review(root, scalar=DEFAULT_SCALAR, after=36, through=40, previous=()):
    require(type(after) is type(through) is int and 36 <= after < through <= 128, "coverage")
    cleaning = measure(scalar, through, previous)
    folders, _ = series(scalar, through, previous)
    require(cleaning == json.loads((scalar/"verification.json").read_bytes()), "original scalar decisions")
    paths = list(manifest(through))[after-36:]
    return review_paths(root, folders, paths, after, through)


def review_paths(root, folders, paths, after, through):
    """Reconstruct positions from signed input states and independent stage records."""
    require([n for n, _, _ in paths] == list(range(after+1, through+1)), "registered windows")
    files, frames = {}, {}
    for label in LABELS:
        bodies, records = read_series(root, label, through-after, files)
        results = frames[label] = []
        for i, (n, cases, data) in enumerate(paths):
            case = cases[label]
            original = data[label]["windows"][n-1]
            record = records[i]
            require(record["window"] == n and record["label"] == label and record["case"] == case
                    and record["clock"] == original["clock"], "same frame and interval")
            packet = json.loads(gzip.decompress((folders[n]/(label+"-svd.json.gz")).read_bytes()))
            require(record["recorder"] == packet["record"]["hashes"], "unchanged accepted and predicted inputs")
            a = checkpoint(bodies[i], label, n-1, case["parent"])
            b = checkpoint(bodies[i+1], label, n, case["checkpoint"])
            checked = audit(a, b, record["rows"], original["clock"], original["intervals"])
            require(record["result"] == checked, "different displacement or sensitivity")
            results.append(dict(window=n, native_job=case["job"], recorder_job=packet["record"]["job"],
                                checkpoint=case["checkpoint"], **checked))
    rows = [row for frame in frames.values() for row in frame]
    require(len(rows) == 6*(through-after), "six frame chains")
    return dict(schema="m2c-b01-lifted-origins-v1", after=after, through=through,
                full_period=False, files=files, frames=frames, endpoints=len(rows),
                intervals=sum(row["intervals"] for row in rows),
                accumulated_turn_changes=sum(row["crossings"] for row in rows),
                maximum_error=max(x["error"] for row in rows for x in row["axes"]),
                maximum_budget_fraction=max(x["ratio"] for row in rows for x in row["axes"]),
                sensitive_windows={k: sum(row["distinguishes"][k] for row in rows)
                                   for k in ("initial_only", "mass_weighted")})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--scalar", type=Path, default=DEFAULT_SCALAR)
    cli.add_argument("--previous", action="append", type=Path, default=[],
                     help="previous cleaning archive, repeat oldest first")
    cli.add_argument("--after", type=int, default=36)
    cli.add_argument("--through", type=int, default=40)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--collect", type=Path, help="directory with the verified origin trace extractions")
    action.add_argument("--check", action="store_true")
    args = cli.parse_args()
    if args.collect:
        collect(args.collect, args.root, args.after, args.through)
    result = review(args.root, args.scalar, args.after, args.through, args.previous)
    path = args.root/"verification.json"
    if args.collect:
        with path.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
    require(result == json.loads(path.read_bytes()), "saved endpoint review changed")
    print({k: v for k, v in result.items() if k not in ("frames", "files")})


if __name__ == "__main__":
    main()
