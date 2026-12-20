"""Retain the synchronized owner runs beside the sealed local chart controls."""
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
records = import_module("accepted-rings.pack")
records.RECORDS += (b"OPCELLS ", b"OPENCELLS ", b"CLOSEGAS ", b"CLOSEFIELD ",
                    b"WRITERRATES ", b"CELLBLOCKS ", b"CELLFAULTS ", b"POLYGONS ",
                    b"TENSORS ", b"SURFACES ", b"FACECUT ", b"OPENFACECUT ")


def main(folder, archive):
    files = {}
    manifest = {"packed": records.collect(folder, "packed", files)}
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
