"""Extract only the two registered stencil inputs from the saved 8168 files."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROWS = (15822, 6761)
WIDTH = 50.0
N = 32**3


def check(ok, text):
    if not ok:
        raise ValueError(text)


def identities():
    rings, peaks, terms, outer = {}, {}, {}, {}
    for line in (HERE.parent / "substeps.txt").read_text().splitlines():
        p = line.split()
        if p[0] == "CHECK":
            s, step, peak, linear = map(int, (p[1], p[3], p[4], p[5]))
            check(s not in outer and not linear, "duplicate step or linear fit")
            outer[s], peaks[s] = step, peak
        elif p[0] == "CELL" and int(p[2]) in ROWS:
            key = int(p[1]), int(p[2])
            check(key not in rings, "duplicate stencil")
            rings[key] = [list(map(int, ids.split(","))) for ids in p[-2:]]
        elif p[0] == "TERM" and p[2] in ("WW", "NN"):
            key = int(p[1]), p[2]
            check(key not in terms, "duplicate peak")
            terms[key] = (float(p[4]), int(p[5]), list(map(float, p[-3:])))
    check(list(outer.values()) == list(range(130, 141)), "incomplete window")
    check(130//64 == 140//64 and set(peaks.values()) == {15822}, "sort or peak changed")
    for s, step in outer.items():
        check(step == s+130, "unexpected clock")
        for i, k in zip(ROWS, ("NN", "WW")):
            check(terms[s, k][1] == i, "peak row changed")
            before, after = rings[s, i]
            for ids in before, after:
                check(ids == sorted(set(ids)) and i in ids and 0 <= min(ids) <= max(ids) < N,
                      "invalid stencil")
            check(before == (after if s == 0 else rings[s-1, i][1]), "stencil chain broken")
    return rings, terms


def extract(folder):
    trace = json.loads((HERE.parents[2] / "local-trace.json").read_text())
    e, = (r for r in trace["epochs"] if r["step"] == 130)
    check(e["a"] == 0.125 and not trace["complete"], "wrong epoch")
    digests = {k: v for k, v in e["sha256"].items() if k.endswith((".bin", ".field"))}
    raw = {k: (folder/k).read_bytes() for k in digests}
    check({k: sha256(v).hexdigest() for k, v in raw.items()} == digests, "archive checksum")
    gas, field, b = (raw[name] for name in ("a-0.1250.bin", "a-0.1250.field", "b-0.1250.bin"))
    check(len(gas) == 8*(6+23*N) and len(b) == 24*N and len(field) == 152+32*N+32,
          "unexpected state size")
    header = struct.unpack_from("<6d", gas)
    check(header[:2] == (0.125, 130) and header[4:] == (N, N), "wrong header")
    check(field[:8] == b"carryA07" and field[8:40] == sha256(gas).digest()
          and field[-32:] == sha256(field[:-32]).digest(), "magnetic state binding")
    check(struct.unpack_from("<Q", field, 144)[0] == N, "cell count")
    x, y, seed = struct.unpack_from("<3d", field, 112)
    check(x == y == 0 and seed > 0, "uniform component")
    rings, _ = identities()
    rows = {}
    for i in sorted({i for target in ROWS for i in rings[0, target][0]}):
        pos = struct.unpack_from("<4d", gas, 8*(6+16*i+12))
        a = struct.unpack_from("<3d", field, 152+24*i)
        rows[str(i)] = [*pos, *(v/seed for v in a)]
    vectors = {str(i): [v/1e-14 for v in struct.unpack_from("<3d", b, 24*i)] for i in ROWS}
    return dict(sha256=digests, step=130, width=WIDTH, seed=seed, near=vectors, rows=rows)


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=1, allow_nan=False))
