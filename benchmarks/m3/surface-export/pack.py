"""Retain the distributed export audit after the ordinary owner costs."""
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
owner = import_module("owner-metrics.pack")
owner.records.RECORDS += (b"LLOYDFLUX ", b"EXPORT ")


def widths(path):
    source, record, summary, done = path.read_text().splitlines()
    if not done.startswith("COMPLETE ") or not summary.startswith("test result: ok. 1 passed"):
        raise ValueError("incomplete layout receipt")
    return dict(source=source, sizes=list(map(int, record.split("LAYOUT ")[1].split())),
                job=done.split()[1:])


def main(folder, archive, old_widths, new_widths):
    files = {}
    manifest = dict(packed=owner.records.collect(folder, "packed", files),
                    widths=[widths(old_widths), widths(new_widths)])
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
