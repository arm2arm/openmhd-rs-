"""Produce a cell-average Fourier reference from one original periodic jitter catalog."""
import argparse
from fractions import Fraction
import gzip
import hashlib
from itertools import islice
import json
import multiprocessing
import os
from pathlib import Path

from initial_geometry import catalog_points, require
from jitter_geometry import PeriodicCover, cycle


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


class FacePairs:
    """Compare both exact cycles in the same chart and order, before floating-point export."""

    def __init__(self):
        self.pending = {}
        self.count = 0

    def add(self, key, sign, exact):
        require(sign in (-1, 1), "reference face orientation")
        first = self.pending.pop(key, None)
        if first is None:
            self.pending[key] = (sign, exact)
        else:
            require(first == (-sign, exact), "opposed exact face polygons differ")
            self.count += 1

    def finish(self):
        require(not self.pending, "unmatched reference faces")
        return self.count


def compare_original(row, original):
    require(all(row[k] == original[k] for k in ("id", "position", "volume", "centroid_offset")),
            "original G02 cell identity, volume or centroid")
    def polygons(cell):
        pairs = {(peer, tuple(image)): cycle(vertices) for peer, image, vertices in cell["polygons"]}
        require(len(pairs) == len(cell["polygons"]), "duplicate reference face")
        return pairs
    require(polygons(row) == polygons(original), "original G02 oriented polygons")
    new, old = (list(map(Fraction, c["harmonic_bounds"])) for c in (row, original))
    require(len(new) == len(old) == 4, "two complex harmonic bounds")
    for i in (0, 2):
        require(all(0 <= vals[i+1] - vals[i] <= Fraction(1, 1 << 94) for vals in (new, old))
                and max(new[i], old[i]) <= min(new[i+1], old[i+1]), "original harmonic enclosure")


_worker_cover = None


def init_worker(cover):
    global _worker_cover
    _worker_cover = cover


def worker_cell(owner):
    return _worker_cover.cell(owner)


def cells(cover, workers):
    ordered = sorted(cover.points)
    owners = iter(ordered)
    if workers == 1:
        yield from map(cover.cell, owners)
    else:
        with multiprocessing.get_context("fork").Pool(workers, initializer=init_worker,
                                                       initargs=(cover,)) as pool:
            # Keep the whole small cover available to the ordered worker pool.
            block_size = len(ordered) if len(ordered) <= 512 else 8 * workers
            while block := list(islice(owners, block_size)):
                yield from pool.imap(worker_cell, block, chunksize=2)


def generate(catalog, receipt, workers, output, previous=None):
    n = receipt["n"]
    require(n in (8, 16, 32, 64) and type(workers) is int and workers >= 1, "C02 resolution and workers")
    catalog_hash = hashlib.sha256(catalog).hexdigest()
    require(receipt["schema"] == "m2c-fixed-wave-generators-v1" and receipt["mesh"] == "jitter"
            and receipt["owners"] == n**3 and receipt["jitter_spacing_fraction"] == "3/20"
            and receipt["seed"] == 20261122 and receipt["catalog_sha256"] == catalog_hash
            and receipt["catalog_bytes"] == len(catalog), "original jitter catalog receipt")
    cover = PeriodicCover(n, catalog_points(catalog, n))
    baseline_hash = None
    if previous is not None:
        require(n == 8, "retained G02 comparison resolution")
        baseline_hash = digest(previous)
        with gzip.open(previous, "rb") as stream:
            baseline = json.load(stream)
        require(baseline["mesh"] == "jitter" and baseline["n"] == n and
                baseline["catalog_sha256"] == catalog_hash and len(baseline["cells"]) == n**3,
                "retained G02 reference origin")

    header = dict(schema="m2c-initial-wave-geometry-v1", mesh="jitter", n=n, catalog_sha256=catalog_hash,
                  method="periodic-bin-cover-exact-edge-walk-v1", radius_squared=str(cover.radius_squared))
    pairs = FacePairs()
    count = min_planes = max_planes = 0
    lower = upper = 0
    scale = 1 << 128
    raw_digest = hashlib.sha256()
    plain_bytes = 0
    partial = output.with_name(output.name + ".partial")
    with partial.open("xb") as file, gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as compressed:
        def write(data):
            nonlocal plain_bytes
            compressed.write(data)
            raw_digest.update(data)
            plain_bytes += len(data)
        write(encode(header)[:-1] + b',"cells":[')
        for row, volume, faces in cells(cover, workers):
            if previous is not None:
                compare_original(row, baseline["cells"][count])
            for key, sign, exact in faces:
                pairs.add(key, sign, exact)
            quotient, remainder = divmod(volume.numerator * scale, volume.denominator)
            lower += quotient
            upper += quotient + bool(remainder)
            planes = row["exact_halfspaces"]
            min_planes = min(min_planes, planes) if count else planes
            max_planes = max(max_planes, planes)
            write((b"," if count else b"") + encode(row))
            count += 1
        face_count = pairs.finish()
        require(count == n**3 and lower <= scale <= upper and upper-lower <= count, "domain volume enclosure")
        if previous is not None:
            require(face_count == baseline["faces"], "original G02 face count")
        write(b'],"faces":' + str(face_count).encode("ascii") + b"}\n")
    # Publish only the closed file, keeping a failed partial available for diagnosis.
    os.link(partial, output)
    partial.unlink()
    return dict(**header, cells=count, faces=face_count, workers=workers,
                volume_interval=list(map(str, (Fraction(lower, scale), Fraction(upper, scale)))),
                minimum_planes=min_planes, maximum_planes=max_planes,
                previous_geometry_sha256=baseline_hash, previous_cells_compared=count if previous is not None else 0,
                raw_sha256=raw_digest.hexdigest(), raw_bytes=plain_bytes,
                compressed_sha256=digest(output), compressed_bytes=output.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("summary", type=Path)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--compare-g02", type=Path)
    args = parser.parse_args()
    with args.receipt.open("rb") as stream:
        receipt = json.load(stream)
    summary = generate(args.catalog.read_bytes(), receipt, args.workers, args.output, args.compare_g02)
    with args.summary.open("xb") as stream:
        stream.write(encode(summary) + b"\n")


if __name__ == "__main__":
    main()
