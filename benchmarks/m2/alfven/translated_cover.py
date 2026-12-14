"""Identify the exact B01 translated-bin snapshot reader qualified in job 1280."""
import hashlib
import io
import json
import tarfile

MODULE = "review_metric_event_window.py"
LEGACY = "7ad6f32f1462df3fc001a2ac6e4c474741076f11f8ca3bbef6fb10510a3522f0"
TRANSLATED = "630d9a6a72ad479036eaffb1dfea26b249eb26e7eeada646e74697d8a753cdc9"
QUALIFICATION = "b0721f43c859d5edf8ced695c82abfb6aaabf2955cbb5a8f9d529c56e70f6d95"
WAVES = ("standing", "travelling")
NATIVE = "0cbf43c2a400208771bce66d53afd7927649a81efd4ef41d02210833beee7e3d"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def pin(body):
    return dict(bytes=len(body), sha256=sha(body))


def file_pin(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return dict(bytes=size, sha256=digest.hexdigest())


def qualified_reader(proof):
    """Extract one known member in memory. Never unpack the source archive."""
    raw = (proof / "verification.json").read_bytes()
    require(sha(raw) == QUALIFICATION, "unknown translated cover proof")
    report = json.loads(raw)
    packed = (proof / "verified-review-comparisons.tar.gz").read_bytes()
    require(pin(packed) == report["archive"] and report["full_original_window_replayed"] is True
            and report["identical_science"] is True and report["job"] == "1280"
            and report["intervals"] == 257 and report["workers"] == 12, "reader qualification")
    name = "full/translated_reader.py"
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        member = archive.getmember(name)
        require(member.isfile() and member.size == report["members"][name]["bytes"],
                "qualified reader member")
        candidate = archive.extractfile(member).read()
    require(pin(candidate) == report["members"][name] and sha(candidate) == TRANSLATED,
            "qualified snapshot reader")
    return candidate
