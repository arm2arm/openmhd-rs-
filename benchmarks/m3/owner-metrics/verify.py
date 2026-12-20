"""Replay synchronized metric storage, scientific payloads and rollback receipts."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
charts = import_module("local-surfaces.verify")
rings, require = charts.rings, charts.require
ROUTED = "a6275f8180498d311662e61b8e12054d06abaef1"
ARCHIVE = ROOT / "tests/reference/m3_owner_metrics" / ROUTED[:10] / "openmpi.tar.xz"
SHA = "9184c9bf3f7fd828c5158300bb6239fc899079141f525b7f3d0313cecee58d4a"


def census(old, new, whole=False):
    steps = [4, 8, 12, 16] if whole else charts.STEPS
    keys = ("POLYGONS", "TENSORS")
    if not whole:
        keys += ("CLOSEGAS", "CLOSEFIELD", "WRITERRATES", "CELLBLOCKS")
    for key in keys:
        require(old[key] == new[key], "changed owner or geometry inventory")
    for rows in (old["SURFACES"], new["SURFACES"], new["FACECUT"]):
        require([int(r[0]) for r in rows] == steps, "missing or stale generation")
    require(new["OPENFACECUT"] == [[str(t+1), *r[1:]]
                                   for t, r in zip(steps[:-1], new["FACECUT"])],
            "reopening storage or materialization")
    for before, after, cut in zip(old["SURFACES"], new["SURFACES"], new["FACECUT"]):
        n, cap, slot, tensors, fans, detail, header, polygons, arrays = map(int, before[1:])
        require(cap == n and before[:2] + before[3:] == after[:2] + after[3:],
                "changed chart, tensor or polygon")
        rows, width, full, traces, trace_width, remote, remote_width, fixed, export = map(int, cut[1:])
        require([width, trace_width, remote_width, export] == [16, 64, 40, 0],
                "unexpected layout or dense export")
        require(rows == (0 if whole else n) and fixed == (8 if whole else 80)
                and full == tensors == int(after[2])
                and full + traces + remote == n and min(traces, remote) >= 0,
                "rank coverage or duplicate allocation")
        heap = tensors*detail + fans*header + polygons + arrays
        extra = rows*width + traces*trace_width + remote*remote_width + fixed
        requested = [cap*slot + heap, full*slot + heap + extra]
        saved = requested[0] - requested[1]
        require(saved == -8 if whole else saved > 0, "net allocation")
        yield dict(faces=n, full=full, transport=traces, remote=remote, extra=extra,
                   requested=requested, saved=saved)


def read(path):
    with tarfile.open(path, "r:xz") as bundle:
        data = {m.name: bundle.extractfile(m).read() for m in bundle}
    return data, json.loads(data["manifest.json"])


def whole_rank(old, new):
    key = "packed/whole4"
    require(new[key+"/checkpoint"] == new["packed/serial4/checkpoint"], "full rank restart")
    serial = rings.trace(new, "packed/serial4", 0, 16)["TICK"]
    log = rings.trace(new, key, 0, 16, serial)
    before = rings.trace(old, key, 0, 16)
    require([r[:-1] for r in before["TICK"]] == [r[:-1] for r in log["TICK"]], "full rank ticks")
    rows = list(census(before, log, True))
    require(all(row == rows[0] for row in rows), "full rank drift")
    [(seconds, peak, _, received)] = log["COST"]
    require(int(received) == 0 and 0 < float(seconds) < float("inf") and int(peak) > 0,
            "full rank costs")
    return dict(seconds=float(seconds), peak_kib=int(peak), **rows[0])


def verify(archive):
    # Replay every registered control and its source/checksum before using the
    # already archived bde6af0f allocation counts and restart payloads.
    list(charts.verify(charts.ARCHIVE))
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    old, baseline = read(charts.ARCHIVE)
    new, candidate = read(archive)
    control, routed = baseline["packed"], candidate["packed"]
    require(control["source"] == charts.LOCAL and routed["source"] == ROUTED, "source")
    jobs = routed["jobs"]
    require(jobs.keys() == control["jobs"].keys() and len({j["job"] for j in jobs.values()}) == 8,
            "job coverage")
    require(len(jobs["fault4"]["nodes"]) == 4 and len(jobs["whole4"]["nodes"]) == 1,
            "fault or full rank count")
    for rank in range(4):
        key = f"packed/fault4/{rank}.txt"
        require(old[key] == new[key], "changed rejection, rollback or retry")
    yield dict(whole_rank=whole_rank(old, new))
    for side in (4, 8):
        old_history, original, reference = rings.case(old, baseline, "packed", side)
        history, current, pairs = rings.case(new, candidate, "packed", side)
        require(history == old_history and pairs == reference, "changed work, traffic or physics")
        images = {mode: rings.compare(old[f"packed/{mode}{side}/checkpoint"],
                                      new[f"packed/{mode}{side}/checkpoint"],
                                      control["binary"], routed["binary"])
                  for mode in ("serial", "prefix", "restart")}
        rows = []
        for rank in range(side):
            before, after = [rings.trace(data, f"packed/restart{side}", rank, 14)
                             for data in (old, new)]
            charts.cells.cell_counts(after, side, False)
            rows.extend(census(before, after))
        for rank in (0, 1):
            prefix = rings.trace(new, f"packed/prefix{side}", rank, 2)
            charts.cells.cell_counts(prefix, side, True)
            require("FACECUT" not in prefix and "OPENFACECUT" not in prefix,
                    "unexpected synchronized prefix")
        fields = {k: [min(r[k] for r in rows), max(r[k] for r in rows)]
                  for k in ("full", "transport", "remote", "extra", "saved")}
        peak = list(map(max, zip(*(r["requested"] for r in rows))))
        yield dict(side=side, control=original, routed=current, matching_bytes=images,
                   peak_requested=peak, observations=len(rows), faces=rows[0]["faces"], **fields)


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
