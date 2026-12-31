"""Locate signed changes in squared divergence from the exact stored columns."""
import argparse
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reversal"))
from frames import BANDS, radii, require

REPORT = "be40eabc8be66aa1028d28d05bf519787e1b5f1e861929b661991948996d8f63"
OPERATORS = ("cell_ls", "face_mean", "face_limited")


def mask(n, tick):
    """Check the periodic radius bins independently in units of 1/1024."""
    require(n in (16, 32) and tick in (11, 12, 13), "grid or tick")
    bins = radii(n, tick)
    direct = [[] for _ in BANDS]
    for i in range(2*n**3):
        z, r = divmod(i, n*n)
        y, x = divmod(r, n)
        u = ((4*x+2*z+3)*(256//n)-2*tick) % 1024
        v = ((2*y+1)*(512//n)-tick) % 1024
        u, v = min(u, 1024-u), min(v, 1024-v)
        square = (4*u*u+5*v*v)*80**2
        k = sum(square >= 5*1024**2*c*c for c in (5, 19, 29))
        direct[k].append(i)
    require(bins == direct, "different cell memberships")
    return dict(zip(BANDS, bins))


def frames(root, n, rule, trial):
    source = (root / f"{rule}.bin.xz").read_bytes()
    require(sha256(source).hexdigest() == trial["archive"], "wrong coupled archive")
    raw = lzma.decompress(source)
    header = f"PAIRED_TUBE_1 {n}\n".encode()
    width = 8+208*2*n**3
    scale = n//16
    steps = list(range(11*scale, 13*scale+1))
    require(raw.startswith(header) and len(raw) == len(header)+width*(1+len(steps))
            and [r["step"] for r in trial["frames"]] == steps, "archive inventory")
    for j, frame in enumerate(trial["frames"], 1):
        start = len(header)+j*width
        row = raw[start:start+width]
        step = frame["step"]
        require(row[:8] == struct.pack("<Q", step)
                and sha256(row).hexdigest() == frame["digest"], "frame digest or step")
        if step not in (12*scale, 13*scale):
            continue
        # The six stored doubles are [13:16] and [23:26] of each cell.
        records = list(struct.iter_unpack("<104x3d56x3d", row[8:]))
        require(len(records) == 2*n**3 and all(c[:3] == c[3:] and all(map(math.isfinite, c))
                for c in records), "different divergence copies")
        columns = list(zip(*(c[:3] for c in records)))
        rms = [math.sqrt(math.fsum(x**2 for x in col)/len(col)) for col in columns]
        require(rms == frame["field"]["divergence_rms"], "stored RMS")
        yield step//scale, columns, rms


def exact_columns(left, right):
    """Convert both complete binary64 columns to integer multiples of 2**-shift."""
    raw = [[x.as_integer_ratio() for x in col] for col in (left, right)]
    shift = max(den.bit_length()-1 for col in raw for _, den in col)
    return shift, [[num << (shift+1-den.bit_length()) for num, den in col] for col in raw]


def parts(local, rim, bins, total, denominator):
    count = len(local)
    require(tuple(bins) == BANDS and
            sorted(i for ids in bins.values() for i in ids) == list(range(count)), "partition")
    rows = {}
    signed = {}
    for name, ids in bins.items():
        cross, square = 0, 0
        for i in ids:
            diff = rim[i]-local[i]
            cross += 2*local[i]*diff
            square += diff*diff
        term = cross+square
        signed[name] = term
        rows[name] = dict(cross=cross/denominator, difference_squared=square/denominator,
                          change=term/denominator, share=term/total if total else None,
                          numerator=term)
    residual = sum(signed.values())-total
    require(residual == 0, "integer signed closure")
    inside = signed["rim"]
    other = total-inside
    return dict(regions=rows, remainder=other/denominator,
                larger="tie" if inside == other else "rim" if inside > other else "rest",
                closure_numerator=residual)


def compare(left, right, masks, rms):
    n = len(left)
    require(n and n == len(right), "column length")
    shift, (local, rim) = exact_columns(left, right)
    # Independent whole-array path, without bins, differences or cross terms.
    a = sum(x*x for x in local)
    b = sum(x*x for x in rim)
    denominator = n << (2*shift)
    total = b-a
    delta = total/denominator
    rounded = rms[1]**2-rms[0]**2
    return dict(shift=shift, cells=n, local_square_sum=a, rim_square_sum=b,
                local_rms=rms[0], rim_rms=rms[1], rms_change=rms[1]-rms[0],
                mean_square_change=delta, rounded_square_minus_change=rounded-delta,
                partitions={key: parts(local, rim, v, total, denominator) for key, v in masks.items()})


def analyze(root, n):
    raw = (root / "prior.json").read_bytes()
    require(sha256(raw).hexdigest() == REPORT, "coupled report")
    grid = json.loads(raw)["grids"][str(n)]
    trials = grid["trials"]
    require(trials["local"]["frames"][0] == trials["rim"]["frames"][0], "different start")
    paths = [frames(root, n, name, trials[name]) for name in ("local", "rim")]
    windows = []
    for (tick, a, ra), (other, b, rb) in zip(*paths):
        require(tick == other, "paired clock")
        metrics = grid["windows"][str(tick)]["metrics"]
        require(ra == metrics["local"]["divergence_rms"] and
                rb == metrics["rim"]["divergence_rms"], "comparison identity")
        masks = dict(opening=mask(n, tick-1), endpoint=mask(n, tick))
        counts = {k: {name: len(v) for name, v in bins.items()} for k, bins in masks.items()}
        moved = sum(len(set(masks["opening"][k])-set(masks["endpoint"][k])) for k in BANDS)
        switched = len(set(masks["opening"]["rim"]) ^ set(masks["endpoint"]["rim"]))
        operators = {key: compare(a[k], b[k], masks, (ra[k], rb[k]))
                     for k, key in enumerate(OPERATORS)}
        windows.append(dict(tick=tick, counts=counts, changed_region=moved,
                            changed_rim=switched, operators=operators))
    require([w["tick"] for w in windows] == [12, 13], "both endpoints")
    return dict(n=n, windows=windows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int, choices=(16, 32))
    args = parser.parse_args()
    print(json.dumps(analyze(Path.cwd(), args.n), indent=2, sort_keys=True, allow_nan=False))
