"""Prepare bounded transfer parts for the independent Alfvén wave review."""

from collections.abc import Mapping
import gzip
from hashlib import sha256
from pathlib import Path, PurePosixPath
import tarfile


PART_BYTES = 4 * 1024 * 1024


class CheckedReader:
    def __init__(self, stream):
        self.stream = stream
        self.hash = sha256()
        self.size = 0

    def read(self, count):
        data = self.stream.read(count)
        self.hash.update(data)
        self.size += len(data)
        return data

    def pin(self):
        return {"bytes": self.size, "sha256": self.hash.hexdigest()}


class TransferPartSink:
    def __init__(self, folder, capacity):
        self.folder = folder
        self.capacity = capacity
        self.buffer = bytearray()
        self.hash = sha256()
        self.size = 0
        self.rows = []

    def flush_part(self):
        if self.buffer:
            name = f"original.part{len(self.rows):04d}"
            with (self.folder / name).open("xb") as stream:
                stream.write(self.buffer)
            self.rows.append([name, len(self.buffer), sha256(self.buffer).hexdigest()])
            self.buffer.clear()

    def write(self, data):
        self.hash.update(data)
        self.size += len(data)
        view = memoryview(data)
        while view:
            count = min(self.capacity - len(self.buffer), len(view))
            self.buffer.extend(view[:count])
            view = view[count:]
            if len(self.buffer) == self.capacity:
                self.flush_part()
        return len(data)


class TransferParts(Mapping):
    """Load at most one checked part for an existing staging call."""

    def __init__(self, folder, rows):
        self.folder = Path(folder)
        self.entries = {name:(size, digest) for name, size, digest in rows}

    def __iter__(self):
        return iter(self.entries)

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, name):
        size, digest = self.entries[name]
        data = (self.folder / name).read_bytes()
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("review part identity differs for " + name)
        return data


def pack_review_inputs(folder, members, *, part_bytes=PART_BYTES):
    """Stream pinned files into the archive format already used by the reviewer."""
    if not members or not 0 < part_bytes <= PART_BYTES:
        raise ValueError("invalid review inventory or transfer part size")
    folder = Path(folder)
    folder.mkdir()
    sink = TransferPartSink(folder, part_bytes)
    # Native traces are already gzipped. Store the outer archive with the
    # same gzip framing and avoid spending CPU to compress them again.
    with gzip.GzipFile(filename="", fileobj=sink, mode="wb", compresslevel=0, mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode="w|", bufsize=65536) as archive:
            for name, (path, expected) in sorted(members.items()):
                target = PurePosixPath(name)
                if target.is_absolute() or ".." in target.parts or target.as_posix() != name or name == ".":
                    raise ValueError("invalid review member name " + name)
                path = Path(path)
                if path.is_symlink() or not path.is_file() or path.stat().st_size != expected["bytes"]:
                    raise ValueError("invalid original review file " + name)
                item = tarfile.TarInfo(name)
                item.size = expected["bytes"]
                with path.open("rb") as stream:
                    verified = CheckedReader(stream)
                    archive.addfile(item, verified)
                    if verified.pin() != expected or stream.read(1):
                        raise ValueError("original review file identity differs for " + name)
    sink.flush_part()
    record = {"original.tar.gz": {"bytes": sink.size, "sha256": sink.hash.hexdigest(), "parts": sink.rows}}
    return TransferParts(folder, sink.rows), record
