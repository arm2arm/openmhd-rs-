"""Store the synchronized owner controls and pinned scratch measurements."""
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
owner = import_module("owner-metrics.pack")
prior = import_module("surface-export.verify")
owner.records.RECORDS += (b"LLOYDFLUX ", b"EXPORT ", b"PUBLICATION ", b"PAIRING ")


def control_packets(folder):
    # Recover the extra tile counts from the original jobs only after
    # verifying every checkpoint, retained line and executable identity.
    control, manifest = prior.metrics.read(prior.ARCHIVE)
    raw = {}
    if owner.records.collect(folder, "packed", raw) != manifest["packed"]:
        raise ValueError("control run identity")
    if raw.keys() != control.keys() - {"manifest.json"}:
        raise ValueError("control file coverage")
    packets = {}
    for key, data in raw.items():
        if key.endswith(".txt"):
            lines = data.splitlines(keepends=True)
            _, name, filename = key.split("/")
            records = [row.decode().split() for row in lines if row.startswith(b"PAIRING ")]
            packets.setdefault(name, {})[filename.removesuffix(".txt")] = records
            data = b"".join(row for row in lines if not row.startswith(b"PAIRING "))
        if data != control[key]:
            raise ValueError("changed control checkpoint or observation")
    return packets


def main(folder, archive, probe, control):
    widths = {}
    for line in probe.read_text().splitlines():
        source, *sizes = line.split()
        widths[source] = list(map(int, sizes))
    files = {}
    manifest = dict(packed=owner.records.collect(folder, "packed", files),
                    widths=widths, control_packets=control_packets(control))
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
