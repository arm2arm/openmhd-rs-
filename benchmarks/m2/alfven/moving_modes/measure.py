"""Collect two original snapshots per B01 trajectory, or replay the compact packets."""
import argparse
import gzip
import hashlib
import json
import lzma
import math
from pathlib import Path

from modes import HERE, measure, require
from check_b01_extension import LABELS, verified_prefix
from check_b01_gauge import digest
from wave_errors import HISTORIES, _review, campaign, extract


END = 108
REGISTRY = HISTORIES[END]
PHYSICAL = "fcd2a3cd75f99edb350c50ffb86737e3e1e3e68daa730fb196db8774142b1497"
INVENTORY = "716894748abd9d1737dabcad4aa51d4cd75a795beb44718aec05b3cabbb8bb1d"
BOUND = 16 << 20


def histories():
    frames, _ = verified_prefix(END)
    record = (REGISTRY/"verification.json").read_bytes()
    require(digest(record)["sha256"] == PHYSICAL and json.loads(record) == _review(REGISTRY, END, frames),
            "signed physical and gauge histories")
    result = {}
    for label in LABELS:
        rows = json.loads(gzip.decompress((REGISTRY/f"{label}.json.gz").read_bytes()))
        result[label] = [(frames[label]["windows"][i], rows[i], key)
                         for i, key in ((0, "before"), (-1, "after"))]
    return result


def read_native(stream, signed, step):
    """Hash the complete stream but keep only its first or last bounded snapshot."""
    h, length, part = hashlib.sha256(), 0, bytearray()
    while chunk := stream.read(1 << 20):
        h.update(chunk)
        length += len(chunk)
        if step == 0:
            part.extend(chunk[:BOUND-len(part)])
        else:
            part.extend(chunk)
            if len(part) >= 2*BOUND:
                del part[:-BOUND]
    require(h.hexdigest() == signed["native_sha256"] and length == signed.get("native_bytes", length),
            "changed native stream")
    start = part.index(f"\nSNAPSHOT {step} ".encode())+1
    marker = f"END_SNAPSHOT {step}\n".encode()
    return bytes(part[start:part.index(marker, start)+len(marker)])


def payload(snapshot, history):
    signed, row, key = history
    step = row[key]["step"]
    require(snapshot.startswith(f"SNAPSHOT {step} ".encode())
            and snapshot.endswith(f"END_SNAPSHOT {step}\n".encode()), "native snapshot boundary")
    data = snapshot[snapshot.index(b"\n")+1:snapshot.rindex(b"\nEND_SNAPSHOT ")+1]
    if key == "after":
        require(step == signed["accepted_steps"] and digest(data)["sha256"] == row["snapshot"],
                "changed W108 checkpoint payload")
    else:
        require(step == 0 and signed["window"] == 1 and row["parent"] is None, "W1 opening")
    return data


def collect(directory, label, roots, history):
    root, inventory = roots
    source = inventory.read_bytes()
    require(digest(source)["sha256"] == INVENTORY, "original W1 inventory")
    entry, = [r for r in json.loads(source)["records"] if r["window"] == 1 and r["label"] == label]
    wave = label.split("-")[0]
    cases = (Path(entry["root"]), Path(campaign(END))/wave/f"window{END}"/"cases"/label)
    snapshots = []
    for case, record in zip(cases, history):
        signed, row, key = record
        require(not case.is_absolute() and ".." not in case.parts, "relative archive location")
        path = root/case/"runs"/signed["job"]
        review = (path/"review.json").read_bytes()
        require(extract(review, label, signed) == row, "changed original review")
        raw = path/"stdout.raw"
        with raw.open("rb") if raw.is_file() else gzip.open(path/"stdout.gz") as stream:
            snapshot = read_native(stream, signed, row[key]["step"])
        data = payload(snapshot, record)
        reviewed = json.loads(review)
        if "boost_endpoints" in reviewed:
            cells = [line.decode() for line in data.splitlines() if line.startswith(b"CELL ")]
            require(cells == reviewed["boost_endpoints"][int(key == "after")],
                    "changed reviewed endpoint cells")
        snapshots.append(snapshot)
    with (directory/f"{label}.xz").open("xb") as writer:
        writer.write(lzma.compress(b"".join(snapshots)))


def compare(actual, archived, path="root"):
    if isinstance(actual, dict):
        require(isinstance(archived, dict) and set(actual) == set(archived), path)
        for k, v in actual.items():
            compare(v, archived[k], path+"."+k)
    elif isinstance(actual, list):
        require(isinstance(archived, list) and len(actual) == len(archived), path)
        for a, b in zip(actual, archived):
            compare(a, b, path)
    elif isinstance(actual, float):
        require(type(archived) is float and math.isfinite(archived), path)
        delta = actual-archived
        if path.endswith(".phase_radians"):
            # The opening response lies on the negative real axis. The sign
            # of its last quadrature bit can change the branch of atan2.
            require(abs(archived) <= math.pi, path)
            delta = math.remainder(delta, math.tau)
        require(abs(delta) <= 2e-12, path)
    else:
        require(actual == archived and type(actual) == type(archived), path)


def replay(directory, histories, record):
    summary = dict(schema="b01-deforming-curl-modes-v1", physical=PHYSICAL, through=END,
                   full_period=False, files={}, frames={})
    path = directory/"verification.json"
    saved = None if record else json.loads(path.read_bytes())
    for label, history in histories.items():
        name = f"{label}.xz"
        raw = (directory/name).read_bytes()
        summary["files"][name] = digest(raw)
        if saved:
            require(digest(raw) == saved["files"][name], "changed endpoint archive")
        data = lzma.decompress(raw)
        marker = b"END_SNAPSHOT 0\n"
        k = data.index(marker)+len(marker)
        results, cells = {}, {}
        for snapshot, link in zip((data[:k], data[k:]), history):
            signed, row, key = link
            payload(snapshot, link)
            result, residual = measure(snapshot, label, row[key])
            results[key] = dict(result, native=signed["native_sha256"], job=signed["job"],
                                review=signed["review"], snapshot=digest(snapshot))
            cells[key] = residual
        require(cells["before"].keys() == cells["after"].keys(), "changed owners")
        summary["frames"][label] = results
        name = f"{label}.residuals.json.gz"
        if record:
            encoded = json.dumps(cells, sort_keys=True, allow_nan=False).encode()
            with (directory/name).open("xb") as writer:
                writer.write(gzip.compress(encoded, mtime=0))
        data = (directory/name).read_bytes()
        summary["files"][name] = digest(data)
        compare(cells, json.loads(gzip.decompress(data)))
    if record:
        with path.open("x") as writer:
            json.dump(summary, writer, sort_keys=True, indent=2, allow_nan=False)
            writer.write("\n")
    compare(summary, json.loads(path.read_bytes()))
    print("Verified 12 native snapshots and 6,144 signed per-cell reconstruction residuals.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, default=HERE/"records", nargs="?")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--collect", choices=LABELS)
    mode.add_argument("--record", action="store_true")
    cli.add_argument("--root", type=Path)
    cli.add_argument("--inventory", type=Path)
    args = cli.parse_args()
    frames = histories()
    if args.collect:
        require(args.root and args.inventory, "original archive inputs")
        collect(args.directory, args.collect, (args.root, args.inventory), frames[args.collect])
    else:
        replay(args.directory, frames, args.record)
