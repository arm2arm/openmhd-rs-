"""Collect verified exports in request order or verify the public byte archive."""

from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tarfile


HERE = Path(__file__).resolve().parent
BINARY = "9cd5091034d77ea4f30dedb8a55e8a566211a154ccd6bff59cb7de2a3a2597dd"
ADAPTER = "30343cba5333b5b60494fa6ee13675b2e576b33988daae68b19ce3cb46f8d546"
PILOT = "9fc0adfcc5c6fb38ef5d325eb5c5b4622086beda2a441a0d5e122ac13b61aa82"
REQUESTS = "b5b6fd9dfd1b8509e9a18f0569b54a0dbd31d388be319db2e574c3690f3e993d"
PREFIX = "om-wall-run-cd6c23e-"
RETRY = "ten-xp-2"
RESCUE = "minus-xp-0"
RESCUE_PACKET = "f35f87cc49b91d80dffe8117d150ad967c5ffa34565cb2933aa82ba7230284ce"
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
FILES = {"wire", "raw", "stderr", "states.json", "state_before", "state_after",
         "ledgers_before", "ledgers_after", "candidate.json", "request.json"}


def sha(blob):
    return sha256(blob).hexdigest()


def require(value, label):
    if not value:
        raise ValueError(label)


def expected_workflow(name):
    if name == RESCUE:
        return "om-wall-rescue-cd6c23e-" + name + ".1"
    prefix = "om-wall-retry-cd6c23e-" if name == RETRY else PREFIX
    return prefix + name + ".1"


def unpack(blob):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:xz") as archive:
        for entry in archive:
            if entry.isdir() and entry.name == "output":
                continue
            require(entry.isfile() and entry.name not in files, entry.name)
            files[entry.name] = archive.extractfile(entry).read()
    return files


def gather(root, requests):
    records, payload = {}, io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:xz") as archive:
        for name in ["preflight", *requests]:
            directory = (root.parent / "wall-retry" if name == RETRY else root) / name
            if name == RESCUE:
                directory = root.parent / "wall-rescue" / name
                for key in ("reana.yaml", "packet.txz"):
                    require((directory / key).read_bytes() == (root / name / key).read_bytes(),
                            "changed stalled submission " + key)
            out = directory / "out"
            workflow = (directory / "intent").read_text().strip() + ".1"
            require(workflow == expected_workflow(name), name)
            status, = json.loads((directory / "status.last").read_bytes())
            require(status["name"] + "." + str(status["run_number"]) == workflow
                    and status["status"] == "finished", name)
            key = "pilot" if name == "preflight" else "output.txz"
            digest = sha((out / key).read_bytes())
            require((out / "verified").read_text().strip() == digest, name)
            spec = json.loads((directory / "reana.yaml").read_bytes())
            step, = spec["workflow"]["specification"]["steps"]
            require(step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == "1"
                    and step["kubernetes_memory_limit"] == "2Gi", name)
            image = step["environment"].split("@sha256:")[-1]
            require(image == IMAGE, name)
            require(sha((directory / "wall").read_bytes()) == BINARY, name)
            require(sha((directory / "observe.py").read_bytes()) == ADAPTER, name)
            if name != "preflight":
                require((directory / "packet.json").read_bytes() == requests[name], name)
            files = {key: (out / key).read_bytes(), "receipt": (out / "receipt").read_bytes(),
                     "execute.sh": (directory / "execute.sh").read_bytes()}
            if name == RETRY:
                first = root / name
                old, = json.loads((first / "status.last").read_bytes())
                require(old["name"] == PREFIX + name and old["status"] == "failed"
                        and str(old["run_number"]) == "1", "original failed workflow")
                require((first / "packet.txz").read_bytes() == (directory / "packet.txz").read_bytes(),
                        "changed retry input")
                for k in ("receipt", "output.txz"):
                    files["original-" + k] = (first / "out" / k).read_bytes()
            records[name] = dict(workflow=workflow, image=image,
                                 packet=sha((directory / "packet.txz").read_bytes()),
                                 files={k: sha(v) for k, v in files.items()})
            for filename, blob in files.items():
                entry = tarfile.TarInfo(name + "/" + filename)
                entry.size = len(blob)
                archive.addfile(entry, io.BytesIO(blob))
    return records, payload.getvalue()


def read_exports(blob, records, requests):
    """The original .txz files are retained, including the archive metadata."""
    all_files = unpack(blob)
    require(set(records) == {"preflight", *requests}, "index")
    require(len(all_files) == 3 * len(records) + 2, "file count")
    result = {}
    for name in ["preflight", *requests]:
        index = records[name]
        require(index["workflow"] == expected_workflow(name), name)
        if name == RESCUE:
            require(index["packet"] == RESCUE_PACKET, "resubmitted wall packet")
        require(index["image"] == IMAGE, name)
        files = {k: all_files[name + "/" + k] for k in index["files"]}
        require(all(sha(v) == index["files"][k] for k, v in files.items()), name)
        receipt = files["receipt"].decode("ascii").splitlines()
        require(receipt[-1] == "complete", name)
        for key, digest in {"wall": BINARY, "observe.py": ADAPTER, "pilot": PILOT,
                            "execute.sh": sha(files["execute.sh"])}.items():
            require(digest + "  " + key in receipt, name + " " + key)
        if name == "preflight":
            require(sha(files["pilot"]) == PILOT, name)
            continue
        require(sha(files["output.txz"]) + "  output.txz" in receipt, name)
        require(sha(requests[name]) + "  packet.json" in receipt, name)
        inner = unpack(files["output.txz"])
        if name == RETRY:
            previous = files["original-output.txz"]
            require(sha(previous) + "  output.txz" in files["original-receipt"].decode().splitlines()
                    and unpack(previous) == inner, "retry differs from preserved output")
        require(set(inner) == {"output/" + k for k in FILES}, name)
        row = {k: inner["output/" + k] for k in FILES}
        for key, data in row.items():
            require(sha(data) + "  " + key in receipt, name + " " + key)
        require(row["request.json"] == requests[name] and not row["stderr"], name)
        candidate = json.loads(row["candidate.json"])
        require(candidate["case"] == name and candidate["binary_sha256"] == BINARY, name)
        require(candidate["input_sha256"] == json.loads(requests[name])["input_sha256"], name)
        result[name] = row
    return result


def inventory(source):
    raw = (source / "requests.jsonl").read_bytes()
    require(sha(raw) == REQUESTS, "request pin")
    requests = {json.loads(b)["case"]: b for b in raw.splitlines(keepends=True)}
    require(len(requests) == 263, "requests")
    return requests


def snapshot(source, collect=None):
    """Keep the one missing observation explicit, without a candidate archive."""
    requests = inventory(source)
    missing = "minus-xp-0"
    requests.pop(missing)
    archive = source / "exports-pending.tar.xz"
    index = source / "exports-pending.json"
    if collect:
        status, = json.loads((collect / missing / "status.last").read_bytes())
        require(status["name"] == PREFIX + missing and status["status"] == "pending"
                and not status.get("started"), "pending observation")
        records, blob = gather(collect, requests)
        read_exports(blob, records, requests)
        info = dict(archive=sha(blob), workflows=records, missing=missing)
        with archive.open("xb") as file:
            file.write(blob)
        with index.open("x") as file:
            json.dump(info, file, indent=2)
            file.write("\n")
    info = json.loads(index.read_bytes())
    blob = archive.read_bytes()
    require(info["missing"] == missing and sha(blob) == info["archive"], "partial archive")
    rows = read_exports(blob, info["workflows"], requests)
    print(f"Archived {len(rows)} of 263 measurements. Missing {missing}. No comparison verdict.")


def verify(source, collect=None):
    requests = inventory(source)
    if collect:
        index, blob = gather(collect, requests)
    else:
        info = json.loads((source / "exports.json").read_bytes())
        blob = (source / "exports.tar.xz").read_bytes()
        require(sha(blob) == info["archive"], "archive")
        index = info["workflows"]
    rows = read_exports(blob, index, requests)
    candidates = b"".join(row["candidate.json"] for row in rows.values())
    if collect:
        info = dict(archive=sha(blob), workflows=index, candidates=sha(candidates))
        for filename, data in (("exports.tar.xz", blob), ("candidates.jsonl", candidates),
                               ("exports.json", (json.dumps(info, indent=2) + "\n").encode())):
            with (source / filename).open("xb") as file:
                file.write(data)
    else:
        require(sha(candidates) == info["candidates"], "candidate digest")
        require(candidates == (source / "candidates.jsonl").read_bytes(), "candidate bytes")
    return rows


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pending"]:
        snapshot(HERE, Path(sys.argv[2]) if len(sys.argv) == 3 else None)
        sys.exit(0)
    data = verify(HERE, Path(sys.argv[1]) if len(sys.argv) == 2 else None)
    print(f"Verified {len(data)} exports against the pinned requests and original receipts.")
