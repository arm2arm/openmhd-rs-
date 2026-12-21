"""Replay both shared-face profiles on the frozen B01 moving snapshots."""
import argparse
import gzip
import io
import json
import lzma
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from cubic import ABS, HERE, assemble, limit, m, recover, require
from measure import LABELS, compare, digest
from m2c_shared_face_map import Stream
from m2c_shared_face_spatial import encode_fields
from oblique_wave import GAMMA

PRIOR = "79dd525458b042f1a565e3524a5130b4ab2c383067c5e61e2a7eb3e388142e90"
PROFILE = "cubic-compact-metric"


class Replies(Stream):
    """Keep the original native output words in invocation order."""
    def __init__(self, data):
        self.reader = io.BytesIO(data)

    def decode(self, profile):
        order = "quadratic" if profile == "metric" else "cubic"
        require(self.label() == f"periodic-shared-face-{order}-curl-v1"
                and self.label() == profile and self.label() == "a-point-b-cell-average-v1"
                and self.count() == 512, "curl profile identity")
        result = self.array(6*512).reshape(512, 6)
        require(np.isfinite(result).all(), "finite native reply")
        return result

    def finish(self):
        require(not self.reader.read(1), "trailing native output")


def invoke(program, data, profile):
    with TemporaryDirectory() as work:
        source, result = Path(work)/"input.bin", Path(work)/"reply.bin"
        source.write_bytes(data)
        subprocess.run([program.resolve(), source, result, "1", "shared", profile],
                       check=True, timeout=120)
        raw = result.read_bytes()
    parsed = Replies(raw)
    row = parsed.decode(profile)
    parsed.finish()
    return row, raw


def endpoints(label):
    src = m.HERE/"records"
    summary = (src/"verification.json").read_bytes()
    require(digest(summary)["sha256"] == PRIOR, "original mode evidence")
    prior = json.loads(summary)
    name = label+".xz"
    raw = (src/name).read_bytes()
    require(digest(raw) == prior["files"][name], "sealed endpoints")
    packet = lzma.decompress(raw)
    marker = b"END_SNAPSHOT 0\n"
    cut = packet.index(marker)+len(marker)
    for side, snapshot in (("before", packet[:cut]), ("after", packet[cut:])):
        ref = prior["frames"][label][side]
        require(digest(snapshot) == ref["snapshot"], "original snapshot")
        rows = [line.split() for line in snapshot.splitlines() if line.startswith(b"CELL ")]
        owners = [row[1] for row in rows]
        require(owners == sorted(set(owners)) and len(owners) == 512, "ordered owners")
        lookup = {owner: i for i, owner in enumerate(owners)}
        stream = io.BytesIO(snapshot)
        _, _, _, built = m.geometry(stream, ref["step"], owners, lookup, None, None, assemble=assemble)
        require(not stream.read() and len(built[0]["area"]) == ref["faces"], "all face incidences")
        z = np.array([m.values(row[5:]) for row in rows])
        require(z.shape == (512, 35) and np.isfinite(z).all(), "complete snapshot")
        yield side, ref, z, built


def pressure(cells, b):
    momentum = cells[:, 8:11]
    return (GAMMA-1.)*(cells[:, 11]/cells[:, 6] -
                       .5*(m.product(momentum, momentum)/(cells[:, 7]*cells[:, 6])+m.product(b, b)))


def signed(actual, expected):
    return {name: limit(actual[:, i]-expected[:, i], name) for i, name in enumerate(m.OPERATORS)}


def observe(mesh, z, row, w):
    b, raw = row[:, :3], row[:, 3:]
    mean = w @ b
    error = float(np.linalg.norm(mean-m.GUIDE)/math.sqrt(1.01))
    require(error <= m.MEAN_LIMIT, "magnetic mean")
    limit(mean-m.GUIDE, "paired magnetic mean", ABS)
    div, limited = m.evaluate(mesh, [b])
    delta = signed(raw, div[0])
    flux = limit(w @ raw[:, 1:], "paired divergence")
    rms = {name: math.sqrt(m.avg(w, column**2)) for name, column in zip(m.OPERATORS, raw.T)}
    p = pressure(z, b)
    require(min(p) > 0 and min(z[:, 7]) > 0, "positive pressure and mass")
    target = z[:, 26:29]
    return dict(mean=mean.tolist(), mean_error=error, minimum_pressure=float(min(p)), rms=rms,
                signed_replay=delta, flux_closure=flux, limited_components=int(limited[0]),
                l1=m.avg(w, m.norm(b-target))/m.AMPLITUDE,
                magnetic=m.harmonic(w, b-m.GUIDE, target-m.GUIDE))


def snapshot(z, ref, built, run, control):
    mesh, cov, third, fan, geometry = built
    a, b, target, exact = z[:, 12:15], z[:, 16:19], z[:, 26:29], z[:, 29:32]
    w = mesh["vol"]/mesh["vol"].sum()
    limit(pressure(z, b)-z[:, 20], "stored pressure")
    first = encode_fields(mesh, a, m.GUIDE, cov)
    base = run(first, "metric")
    original = observe(mesh, z, base, w)
    original.update(field_replay=limit(base[:, :3]-b, "four-width B", ABS),
                    signed_snapshot=signed(base[:, 3:], z[:, 32:35]))
    limit(original["l1"]-ref["budget"]["l1"], "baseline L1")
    for name in m.OPERATORS:
        limit(original["rms"][name]-ref["divergence"]["native"]["rms"][name], "baseline RMS")
    item = dict(snapshot=ref["snapshot"], geometry=geometry, control=original)
    if control:
        return item

    fields, checks = recover(mesh, fan, [a, exact, a-exact, np.ones_like(a)])
    measured, frozen, change, constant = fields
    checks["constant"] = limit(constant, "constant gauge", ABS)
    checks["linear"] = limit(measured-frozen-change, "linearity", ABS)
    tail = b"M2CCUB01"+third.astype("<f8").tobytes()
    for name, input_bytes, field in (("exact", encode_fields(mesh, exact, m.GUIDE, cov), frozen),
                                     ("stored", first, measured)):
        row = run(input_bytes+tail, PROFILE)
        residual = row[:, :3]-(field+m.GUIDE)
        item[name] = dict(observe(mesh, z, row, w), field_replay=limit(residual, name+" cubic B", ABS))
    # The stored invocation is last. Use independent quadrature for s,p
    # and keep the signed difference of the native and independent fields.
    item["budget"] = m.split(w, row[:, :3]-target, frozen+m.GUIDE-target, change, residual)
    limit(item["budget"]["l1"]-item["stored"]["l1"], "stored L1")
    limit(item["budget"]["absolute"]["spatial"]-item["exact"]["l1"], "exact L1")
    item["fit"] = checks
    return item


def trajectory(label, program=None, data=None, control=False):
    parsed = Replies(data) if data is not None else None
    packet, inputs, frames = bytearray(), [], {}

    def run(source, profile):
        inputs.append(digest(source))
        if program:
            row, raw = invoke(program, source, profile)
            packet.extend(raw)
            return row
        return parsed.decode(profile)

    for side, ref, z, built in endpoints(label):
        row = snapshot(z, ref, built, run, control)
        frames[side] = row
        print(label, side, "control", row["control"]["field_replay"],
              max(row["control"]["signed_snapshot"].values()),
              "certified", row["geometry"]["certified"], flush=True)
    if parsed:
        parsed.finish()
    frames["inputs"] = inputs
    return frames, bytes(packet)


def replay(directory, record):
    path = directory/"verification.json"
    old = None if record else json.loads(path.read_bytes())
    summary = dict(schema="b01-moving-cubic-v1", through=108, prior=PRIOR,
                   support=PROFILE, files={}, frames={})
    for label in LABELS:
        name = label+".bin.gz"
        raw = (directory/name).read_bytes()
        summary["files"][name] = digest(raw)
        if old is not None:
            require(digest(raw) == old["files"][name], "changed native reply")
        summary["frames"][label], _ = trajectory(label, data=gzip.decompress(raw))
    if record:
        with path.open("x") as writer:
            json.dump(summary, writer, sort_keys=True, indent=2, allow_nan=False)
            writer.write("\n")
    compare(summary, json.loads(path.read_bytes()))
    print("Verified 12 four-width controls and 24 cubic replies.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, default=HERE/"records", nargs="?")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--collect", choices=LABELS)
    mode.add_argument("--control", action="store_true")
    mode.add_argument("--record", action="store_true")
    cli.add_argument("--program", type=Path)
    args = cli.parse_args()
    require(bool(args.collect or args.control) == bool(args.program), "program for native runs only")
    if args.control:
        for label in LABELS:
            trajectory(label, args.program, control=True)
    elif args.collect:
        _, blob = trajectory(args.collect, args.program)
        with (args.directory/(args.collect+".bin.gz")).open("xb") as writer:
            writer.write(gzip.compress(blob, mtime=0))
    else:
        replay(args.directory, args.record)
