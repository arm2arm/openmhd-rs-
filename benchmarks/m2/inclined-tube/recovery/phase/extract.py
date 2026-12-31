"""Re-read one archived accepted tube trajectory without the original reader."""
import argparse
import hashlib
import io
import json
import lzma
import math
from pathlib import Path
import re
import struct

PIN = {
    "local16": "f6161655b48d64cc60b0b5be12e4125841e80568367154f3eef5a421bdf007c5",
    "local32": "f4c6c82f084edb15deea68d689efd4c6e7efc03504187036e12410775369813d",
    "jump16": "a65996d24a9bd26cc80fd04a442724e6edd8884439b6e6bbc1a2819506087339",
    "jump32": "ecfd1e5c5b8491210fd1c565d73019a8733b3104eef2f2c9ffb24cc3a0a65b4a",
}
SCALE = .001
METRICS = ("energy", "axial")
TERMS = ("final", "face", "recovery", "projection", "screen")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked(path, expected):
    buf = Path(path).read_bytes()
    require(hashlib.sha256(buf).hexdigest() == expected, "changed archive "+str(path))
    return buf


def binary(blob, n, name, reference, hashes):
    count = 2*n**3
    raw = io.BytesIO(blob)
    require(raw.readline(80) == f"PAIRED_TUBE_1 {n}\n".encode(), "pair header")
    errors = []
    for sample, step in enumerate((0, 4*n)):
        require(raw.read(8) == struct.pack("<Q", step), "pair order")
        buf = raw.read(208*count)
        require(len(buf) == 208*count, "short frame")
        cells = list(struct.iter_unpack("<26d", buf))
        require(all(all(map(math.isfinite, c)) and c[0] > 0 and c[5] > 0 for c in cells),
                "gas or field")
        totals = [math.fsum(c[k] for c in cells) for k in range(5)]
        ref, accepted = hashlib.sha256(), hashlib.sha256()
        for row, b in struct.iter_unpack("<128s32x24s24x", buf):
            ref.update(row)
            accepted.update(b)
        require(ref.hexdigest() == hashes[sample], "changed Drift frame")
        if not step:
            require(all(c[6:16] == c[16:] and c[:4] == (n**-3,)*3+(2*n**-3,)
                        and abs(c[5]-1) <= 1e-12 for c in cells), "initial state")
            gas = totals
            seed = [c[10:13] for c in cells]
            b2 = math.fsum(math.hypot(*v)**2 for v in seed)/count
        else:
            scales = [gas[0]] + [math.sqrt(2*gas[0]*gas[-1])]*3 + [gas[-1]]
            require(max(abs(x-y)/r for x, y, r in zip(gas, totals, scales)) <= 1e-10,
                    "conserved gas totals")
        # Translate each initial owner forward by the exact cell displacement.
        shift = step//64
        mapped = [None]*count
        for i, b in enumerate(seed):
            z, q = divmod(i, n*n)
            y, x = divmod(q, n)
            j = ((z+2*shift) % (2*n)*n+(y+shift) % n)*n+(x+shift) % n
            mapped[j] = b
        for case, col in (("drift", 10), (name, 20)):
            fields = [c[col:col+3] for c in cells]
            old = reference[case][sample]
            energy = math.fsum(math.hypot(*v)**2 for v in fields)/count/b2
            axial = math.fsum(abs((2*z-x)/math.sqrt(5)) for x, _, z in fields)/count/math.sqrt(b2)
            mean = math.hypot(*(math.fsum(a) for a in zip(*fields)))/count/SCALE
            dist = math.fsum(math.dist(a, b) for a, b in zip(fields, mapped))/count/SCALE
            div = [math.sqrt(math.fsum(c[col+j]**2 for c in cells)/count) for j in (3, 4, 5)]
            require(mean <= 1e-9, "mean field")
            actual = [energy, axial, mean, dist, *div]
            prior = [old["energy"], old["axial"], old["mean_over_scale"],
                     old["translation"], *old["divergence_rms"]]
            errors.extend(abs(a-b) for a, b in zip(actual, prior))
    require(not raw.read(1) and max(errors) <= 1e-10, "independent frame")
    return b2, max(errors), accepted.hexdigest()


def stage(line, idx, columns):
    tokens = line.split()
    require(len(tokens) == columns and tokens[:2] == [str(1+idx//2), str(idx % 2)]
            and re.fullmatch("[0-9a-f]{64}", tokens[2]), "stage order")
    data = list(map(float, tokens[3:]))
    require(all(map(math.isfinite, data)) and min(data[:9]) >= 0 and
            max(data[2:9:3]) <= 1e-9*SCALE, "stage field")
    return data


def projection(line, i, face, state):
    tokens = line.split()
    require(len(tokens) == 31 and int(tokens[0]) == i and
            all(re.fullmatch("[0-9a-f]{64}", x) for x in tokens[1:4]), "frozen order")
    v = list(map(float, tokens[4:]))
    require(all(0 <= x < math.inf for x in v) and max(v[2:21:3]) <= 1e-9*SCALE and
            max(v[21:26]) <= 1e-10 and v[-1] <= 1e-9, "frozen error")
    require(v[:6] == face[3:9] and v[18:21] == state[6:9], "different frozen fields")
    return v[9:11], tokens[3]


def series(steps, scale, start):
    rows = [[start, 0., 0.]]
    if steps[0][2] is not None:
        rows[0] += [0., 0.]
    for target, final, projected in steps:
        before = rows[-1]
        delta = [target/scale-before[0], (final-target)/scale]
        if projected is not None:
            delta += [(projected-target)/scale, (final-projected)/scale]
        require(len(delta)+1 == len(before), "mixed projection")
        row = [final/scale, *(x+y for x, y in zip(before[1:], delta))]
        require(abs(start+row[1]+row[2]-row[0]) <= 1e-10 and
                (len(row) == 3 or abs(row[3]+row[4]-row[2]) <= 1e-10), "signed closure")
        rows.append(row)
    return rows


def extract(key):
    n, name = int(key[-2:]), key[:-2]
    old = json.loads(checked("control.json", PIN[key]))
    run = old["run"] if key == "local32" else old["runs"][name]
    def data(file):
        return lzma.decompress(checked(file, run["files"][file]))
    b2, error, digest = binary(data("pairs.bin.xz"), n, name, old["frames"],
                               run["checks"]["frame_hashes"])
    gas = data("stages.txt.xz").decode().splitlines()
    flux = data("flux.txt.xz").decode().splitlines()
    require(len(gas) == len(flux) == 8*n, "stage count")
    if name == "local":
        history = data("recovery.txt.xz").decode().splitlines()
        require(history[0].split()[:3] == ["FROZEN_CURL_1", str(n), "8"]
                and len(history) == 4*n+1, "frozen header")
    drift_hash = hashlib.sha256()
    previous = b2
    records = {"drift": [], name: []}
    for idx, (g, f) in enumerate(zip(gas, flux)):
        x, y = stage(g, idx, 20), stage(f, idx, 19)
        tokens = g.split()
        drift_hash.update((" ".join(tokens[:9]+tokens[12:])+"\n").encode())
        require(x[9] == x[14] == 0. and min(x[12:14]) > 0 and 0 <= x[15] <= 1e-9
                and x[16].is_integer() and x[16] >= 0 and
                max(abs(x[3]-previous-x[10]), abs(x[0]-x[3]-x[11])) <= 1e-11*b2,
                "reference checks")
        require(min(y) >= 0 and 0 < y[9] <= 1 and y[10] <= 1e-12 and
                y[11] <= 1e-11 and y[12] <= 1e-9, "face checks")
        if idx % 2:
            previous = x[0]
            p = [None, None]
            if name == "local":
                i = 1+idx//2
                p, last = projection(history[i], i, y, x)
            records["drift"].append((y[:2], x[:2], [None, None]))
            records[name].append((y[3:5], x[6:8], p))
    require(drift_hash.hexdigest() == run["checks"]["reference_sha256"], "changed Drift")
    if name == "local":
        require(last == digest, "changed final field")
    curves = {}
    for case, steps in records.items():
        curves[case] = {}
        for j, metric in enumerate(METRICS):
            samples = [(a[j], b[j], p[j]) for a, b, p in steps]
            rows = series(samples, math.sqrt(b2) if j else b2, 0. if j else 1.)
            base = old["frames"][case][-1]
            signed = base[metric+"_changes"]
            values = [base[metric], signed["face"], signed["recovery"]]
            if case == "local":
                record = old["recovery"] if n == 32 else old["recovery"]["local"]
                detail = record["changes"][metric]
                values.extend([detail["null"]+detail["longitudinal"], detail["screen_net"]])
            error = max(error, *(abs(a-b) for a, b in zip(rows[-1], values)))
            curves[case][metric] = rows
    require(error <= 1e-10, "archived endpoint")
    return dict(case=key, maximum_archive_error=error, initial_b2=b2, curves=curves)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=PIN)
    print(json.dumps(extract(parser.parse_args().case), allow_nan=False, sort_keys=True))
