"""Audit the two registered W1 to W2 cross-runtime resumes."""

import gzip
import json
import math
import struct
from hashlib import sha256
from uuid import UUID

from replay import identity, require, sha
from runtime_archive import BUILDS, ROOT, check as check_steps
from runtime_window import CATALOG, LABELS, METHOD


DEFAULT = ROOT.parent/"b01-runtime-restart-20261215"
DECISION = "32a263349f8da93543e5a16db7534086fd8e32ab3f768b189166316cbc1ad034"
SOURCE, BINARY = BUILDS["portable-wave"][:2]
FINGERPRINT = "d55e9a9ad086f6eef5fccdff5cd05142decd05d5aec4b51c6c9559604c5a5bad"
HARNESS = "e77ad1c5e829127a7dd5f442a3378fd22fa9bd33"
DOMAIN = b"m2c-oblique-metric-split-resolved-limiters-window-v1"
SIZE = 82500
JOBS = {"travelling-0": [3809, 3819], "standing-2": [3810, 3820]}
BOOST = {"0": (0., 0., 0.), "2": (10., 7., -3.)}


def metadata(data, label, window):
    """Check the sealed format and reconstruct its case ID from the catalogue."""
    require(identity(data) == (FINGERPRINT, BINARY), "wrong executable or source")
    wave, boost = label.split("-")
    translation = struct.pack("<3d", *BOOST[boost])
    require(data[32:56] == translation, "frame translation")
    base = sha256(DOMAIN + struct.pack("<BI", wave == "standing", 128)
                  + bytes.fromhex(CATALOG)).digest()
    case = sha256(base + translation).digest()
    time = struct.pack("<d", window * (1. / math.sqrt(14.) / 128))
    expected = (struct.pack("<Q", len(DOMAIN)) + DOMAIN + struct.pack("<Q", len(case))
                + case + struct.pack("<QQ", window, 8) + time)
    require(data[136:268] == struct.pack("<Q", len(expected)) + expected, "window metadata")
    # Anchor, width, gamma, mean field, reference velocity and field scale.
    require(data[380:388] == time, "physical clock")


def verify_receipt(r, data, label, window, parent):
    metadata(data, label, window)
    wave, boost = label.split("-")
    verb = "checkpoint" if window == 1 else "resume"
    args = [METHOD + verb, wave, "catalog.txt", "4", "128", "8", boost]
    if window == 2:
        args.append("parent.bin")
    args.append("checkpoint.bin")
    require(r["args"] == args and r["label"] == label and r["window"] == window
            and r["parent"] == parent and r["checkpoint"] == sha(data), "run identity")
    require(r["binary"] == BINARY and r["fingerprint"] == FINGERPRINT
            and r["catalog"] == CATALOG, "build or inputs")
    require(type(r["intervals"]) is int and r["intervals"] >= 256
            and r["snapshots"] == r["intervals"] + 1 and r["ticks"] == 2**20, "clock")
    require(type(r["bytes"]) is int and r["bytes"] > 0
            and len(bytes.fromhex(r["raw"])) == 32, "stream identity")


def audit(record, packets):
    require(set(packets) == set(record["archives"]) == set(record["frames"]) == set(LABELS),
            "missing or extra wave")
    require(record["source"] == SOURCE and record["harness"] == HARNESS
            and record["controls"] == 3808 and record["passed"] is True, "scope")
    workflows = set()
    total_bytes = intervals = 0
    for label in LABELS:
        frame = record["frames"][label]
        workflow = UUID(frame["workflow"])
        require(workflow not in workflows and workflow.version == 4
                and frame["jobs"] == JOBS[label], "execution identity")
        workflows.add(workflow)
        require(record["archives"][label] == sha(packets[label]), "compressed hash")
        data = gzip.decompress(packets[label])
        require(len(data) == 3*SIZE, "checkpoint inventory")
        seed, native, remote = data[:SIZE], data[SIZE:2*SIZE], data[2*SIZE:]
        verify_receipt(frame["initial"], seed, label, 1, "-")
        verify_receipt(frame["native"], native, label, 2, sha(seed))
        verify_receipt(frame["remote"], remote, label, 2, sha(seed))
        require(native == remote and frame["checkpoint_identical"] is True, "terminal image")
        require(frame["native"] == frame["remote"] and frame["stream_identical"] is True,
                "complete W2 comparison")
        total_bytes += frame["native"]["bytes"]
        intervals += frame["native"]["intervals"]
    return dict(frames=len(workflows), intervals=intervals, bytes_per_host=total_bytes)


def load(root=DEFAULT):
    receipt = (root/"two-windows.json").read_bytes()
    require(sha(receipt) == DECISION, "decision hash")
    return json.loads(receipt), {k: (root/(k + ".bin.gz")).read_bytes() for k in LABELS}


def check():
    require(check_steps()["portable-wave"]["misses"] == [], "one-step comparison")
    return audit(*load())


if __name__ == "__main__":
    print(check())
