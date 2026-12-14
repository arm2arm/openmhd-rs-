"""Read native moving checkpoints for comparison. Never rewrite a restart."""
import hashlib
import json
from pathlib import Path
import struct
import sys

MOVING = 0x4D344D5600000001
POINT = 0x4D32433300000001
RESIDUAL = 0x4D3243330000000B


def envelope(data):
    magic, version, size = struct.unpack_from("<16sQQ", data)
    if (magic != b"OPENMHD-RESTART\0" or size+64 != len(data)
            or hashlib.sha256(data[:-32]).digest() != data[-32:]):
        raise ValueError("invalid native envelope")
    return version


def state(data, binary):
    """Compare every byte except two build IDs and the two enclosing checksums."""
    if envelope(data) != MOVING:
        raise ValueError("unexpected moving format")
    size, = struct.unpack_from("<Q", data, 32)
    if size+72 >= len(data):
        raise ValueError("invalid nested length")
    end = 40+size
    version = envelope(data[40:end])
    # The mesh-scaled residual format encodes three method selectors first.
    at = 72+{POINT: 0, RESIDUAL: 24}[version]
    if (end-32 <= at+80 or struct.unpack_from("<Q", data, at) != (32,)
            or struct.unpack_from("<Q", data, at+40) != (32,)
            or data[at+48:at+80].hex() != binary):
        raise ValueError("invalid build ID or unexpected executable")
    body = data[:at+8]+data[at+40:at+48]+data[at+80:end-32]+data[end:-32]
    return body, data[at+8:at+40].hex()


def compare(folders):
    reference, reports = {}, {}
    for folder in folders:
        run = json.loads((folder/"run.json").read_bytes())
        case = (run["problem"], run["mode"], run["segments"]["prefix"]["ranks"],
                run["segments"]["direct"]["ranks"])
        job = str(run["job"])
        if job in reports:
            raise ValueError("duplicate job")
        reports[job] = report = {}
        for tag in ("prefix", "serial"):
            data = (folder/tag).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != run["segments"][tag]["checkpoint"]:
                raise ValueError("unrecognized checkpoint")
            body, source_id = state(data, run["binary"])
            if report.setdefault("source_id", source_id) != source_id:
                raise ValueError("source changed between checkpoints")
            if reference.setdefault((case, tag), body) != body:
                raise ValueError(f"{job} {tag} state differs from previous build")
            report[tag] = dict(file=digest, compared_bytes=len(body),
                               sha256=hashlib.sha256(body).hexdigest())
    return reports


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("provide at least two case directories")
    print(json.dumps(compare(map(Path, sys.argv[1:])), indent=2, sort_keys=True))
