"""Package the independently repeated wave traces by motion and particle count."""
import argparse
from io import BytesIO
import json
import lzma
from pathlib import Path
import tarfile

from campaign import read
from moving import CASES
from replay import require, sha


def pack(root, repeat, binary, group, out):
    cases = sorted(c for c in CASES if c.split("-")[0]+("-d16" if "d16" in c else "-d8") == group)
    require(cases, "group")
    with tarfile.open(out, "w:xz", format=tarfile.USTAR_FORMAT, preset=4) as archive:
        for case in cases:
            for level in (1, 2):
                key = f"{case}-{level}"
                report = read(repeat, case, level, binary)
                for filename in ("trace.xz", "report.json", "receipt.json"):
                    data = (repeat/key/filename).read_bytes()
                    previous = (root/key/filename).read_bytes()
                    if filename == "receipt.json":
                        a, b = json.loads(data), json.loads(previous)
                        for record in (a, b):
                            require(record.pop("seconds") > 0, "wall time")
                        require(a == b, "repeat identity")
                    else:
                        require(data == previous, "repeated trajectory differs")
                    if filename == "trace.xz":
                        data = lzma.decompress(data)
                        filename = "trace.txt"
                        require(sha(data) == report["trace"], "raw trace")
                    member = tarfile.TarInfo(key+"/"+filename)
                    member.size = len(data)
                    archive.addfile(member, BytesIO(data))
                print(key, report["trace"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("repeat", type=Path)
    parser.add_argument("digest")
    parser.add_argument("group")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    pack(args.original, args.repeat, args.digest, args.group, args.output)
