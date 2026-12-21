"""Verify the frozen binary archive and recompute the static decisions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from attribution import audit
from measure import FAMILIES, assess, require, single


HERE = Path(__file__).resolve().parent
DIGEST = "642ed9761f53c9399b9cc7584bb8097b6f177cd85e856f689f0d1d39c1ad91e4"


def restore(root):
    path = HERE / "observations.tar.gz"
    require(sha256(path.read_bytes()).hexdigest() == DIGEST, "wrong archive")
    keys = [f"{family}-n{n}" for family in FAMILIES for n in (8, 16)] + ["cube-n32", "o02-n32"]
    expected = {"full.json"} | {key + "/" + name for key in keys
                                for name in ("result.json", "cubic.bin", "quintic.bin")}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            require(member.isfile() and member.name in expected, "unknown or duplicate member")
            expected.remove(member.name)
            file = root / member.name
            file.parent.mkdir(exist_ok=True)
            with file.open("xb") as out:
                out.write(archive.extractfile(member).read())
    require(not expected, "incomplete archive")


def verify(root):
    levels = {}
    report = {}
    for family in FAMILIES:
        rows = [single(root, family, n) for n in (8, 16)]
        release = assess(rows)["release_32"]
        require(release == (root / f"{family}-n32").is_dir(), "unexpected fine case")
        if release:
            rows.append(single(root, family, 32))
        report[family] = assess(rows)
        levels[family] = rows
    require(report == json.loads((root / "full.json").read_bytes()), "decision changed")
    return dict(archive_sha256=DIGEST, verdict=report, measurements=levels, signed=audit(root))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path, help="write a new evidence file instead of matching the archive review")
    args = cli.parse_args()
    with TemporaryDirectory() as work:
        root = Path(work)
        restore(root)
        result = verify(root)
    if args.record:
        with args.record.open("x") as out:
            out.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    else:
        require(json.loads((HERE / "review.json").read_bytes()) == result, "review differs")
    for family, rows in result["measurements"].items():
        print(family, len(rows), result["verdict"][family].get("ladder_passed", "held at 16"))
    print("Signed replays and raw measurements match.")
