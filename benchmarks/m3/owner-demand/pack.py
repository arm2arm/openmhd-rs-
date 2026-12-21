"""Collect ordered owner evidence using the original sanitized record set."""
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
owner = import_module("owner-publication.pack").owner
owner.records.RECORDS += (b"DEFERRED ",)


def main(folder, archive, probe):
    widths = {}
    for line in probe.read_text().splitlines():
        source, *sizes = line.split()
        widths[source] = list(map(int, sizes))
    files = {}
    manifest = dict(packed=owner.records.collect(folder, "packed", files), widths=widths)
    files["manifest.json"] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    with tarfile.open(archive, "x:xz") as out:
        for name, data in sorted(files.items()):
            if not name.endswith("/checkpoint") and (b"/" in data or b"@" in data):
                raise ValueError("unexpected path or address in rank log")
            header = tarfile.TarInfo(name)
            header.size = len(data)
            out.addfile(header, io.BytesIO(data))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
