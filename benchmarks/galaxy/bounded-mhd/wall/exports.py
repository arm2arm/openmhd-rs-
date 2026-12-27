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
IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
FILES = {"wire", "raw", "stderr", "states.json", "state_before", "state_after",
         "ledgers_before", "ledgers_after", "candidate.json", "request.json"}


def sha(blob):
    return sha256(blob).hexdigest()


def require(value, label):
    if not value:
        raise ValueError(label)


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
            directory = root / name
            out = directory / "out"
            workflow = (directory / "intent").read_text().strip() + ".1"
            require(workflow == PREFIX + name + ".1", name)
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
    require(len(all_files) == 3 * len(records), "file count")
    result = {}
    for name in ["preflight", *requests]:
        index = records[name]
        require(index["workflow"] == PREFIX + name + ".1", name)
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


def verify(source, collect=None):
    raw = (source / "requests.jsonl").read_bytes()
    require(sha(raw) == REQUESTS, "request pin")
    requests = {json.loads(b)["case"]: b for b in raw.splitlines(keepends=True)}
    require(len(requests) == 263, "requests")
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
    data = verify(HERE, Path(sys.argv[1]) if len(sys.argv) == 2 else None)
    print(f"Verified {len(data)} exports against the pinned requests and original receipts.")
