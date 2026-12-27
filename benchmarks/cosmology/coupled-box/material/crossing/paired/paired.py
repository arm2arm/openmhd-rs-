#!/usr/bin/env python3
"""Replay the coupled pressure experiment and decompose its measured response."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import zlib

from support import BASE, Observer, m, r, require, response
import replay
import widths


SOURCE = "2c36f4ca4bc1c38a94e61edcf93c285c286fd5a1"
BINARY = "00be48505e117f50fdd497f4720e2c04bcbd870f8155f886cfec63f19d684615"
TAG = b"PAIRED_V1"
PINS = {
    "rows/provenance": "2ce829c0f80c22aff92dfa7417750edc7184951cd31720e3886d5be0e70bf2a2",
    "through-98": "3930bdb3e3feaf884b8ceb929222f4c56a94d3451d48ce67d3cbd5c67e3c2b49",
    "through-128": "539edc61dc288f2923580cc387cdc034a15b23e0b517f712cddcc23948747e5b",
    "through-192": "88a127cff992b887958fe9529636dbbf778ae9a63f8716f6c8ef2330a4a770eb",
    "widths": "7905da4697a00103644eed362fae59226360fc57afb9f78949cafcb2c1f4c417",
}


def key(clock, end):
    require(clock in r.CLOCKS and end in r.ENDS, "unregistered pair")
    return f"paired-{r.N}-{clock}-{end}"


def command(clock, end):
    key(clock, end)
    return ["timeout", "1800", "./solver", "paired", str(r.N), str(clock), str(end)]


def inventory(meta, files, through):
    require(through in r.ENDS and meta["revision"] == SOURCE
            and meta["binaries"]["sheet-force"] == BINARY and meta["profile"] == "release"
            and meta["codegen_units"] == 16 and meta["lto"] == "off", "paired release")
    groups = [{key(c, e) for c in r.CLOCKS for e in r.ENDS if e <= stop}
              for stop in r.ENDS if stop >= through]
    require(set(meta["runs"]) in groups and set(files) == {n+".txt.gz" for n in meta["runs"]},
            "paired inventory")


def packet(packed, job, clock, end):
    name = key(clock, end)
    lfs = job["trailing_lfs_removed"]
    require(job["inputs"] == {"solver": BINARY} and job["args"] == command(clock, end)
            and job["group"] == "pac27r"+str(end)
            and all(type(job[k]) is int for k in ("return_code", "cpu", "threads"))
            and job["return_code"] == 0 and job["threads"] == job["cpu"] == 1
            and job["memory"] == "2Gi" and job["compression"] == "gzip"
            and type(lfs) is int and lfs in (0, 1), "receipt "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "resources "+name)
    require(sha256(packed).hexdigest() == job["archived_sha256"], "archive digest "+name)
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"], "native digest "+name)
    r.c.split(raw, r.N, clock, end, TAG)
    return raw


def prior(report, meta, end, previous):
    require(report["through"] == end and report["passed"] is True
            and report["revision"] == SOURCE and report["binary"] == BINARY
            and report["native_pins"] == PINS and report["prior_sha256"] == previous
            and report["cases"].keys() == {key(c, end) for c in r.CLOCKS}, "prior release")
    for clock in r.CLOCKS:
        name = key(clock, end)
        item, job = report["cases"][name], meta["runs"][name]
        steps = end*clock//192
        require(item["passed"] is True and item["steps"] == steps and item["boundaries"] == steps+1
                and (item["mode"], item["clock"], item["n"], item["end"]) == ("paired", clock, r.N, end)
                and all(item[k] == job[k] for k in ("output_sha256", "archived_sha256")),
                "earlier history "+name)


def release(directory, meta, clock, through, smooth, earlier):
    """Authenticate the paired tag before sharing only the old body comparators."""
    prefixes = {}
    last = None
    for end in r.ENDS:
        if end > through:
            break
        name = key(clock, end)
        raw = packet((directory/(name+".txt.gz")).read_bytes(), meta["runs"][name], clock, end)
        body = b"STREAM_V1"+raw[len(TAG):]
        initial = r.c.opening(smooth, body, r.N, clock, end)
        if last:
            old, shorter = last
            prefixes[str(old)] = r.c.prefix(shorter, body, r.N, clock, old, end)
        if end < through:
            item = earlier[end]["cases"][name]
            require(item["prefix_sha256"] == prefixes and item["initial_sha256"] == initial,
                    "earlier body digests")
        last = end, body
    return raw, initial, prefixes


def reference(name):
    return replay.read(BASE/"refine"/(name+".json"), PINS[name])[0]


def common(states, profiles, through):
    """Project onto precisely the earlier 64-layer physical intervals on both sides."""
    tracks = {k: {s["step"]: s for s in v["screen"]["track"]} for k, v in profiles.items()}
    rows = [widths.row_at(j, side, sign, states, tracks)
            for j, state in enumerate(states[64]) if state.a > .4 for side, sign in r.front.SIDES]
    original = [row for row in reference("widths")["rows"] if row["step"] <= 2*through]
    require(len(rows) == len(original), "reference frame count")
    for now, old in zip(rows, original):
        for k in ("step", "a", "side", "face", "intervals"):
            widths.identical(old[k], now[k])
        widths.identical(old["samples"]["coarse"], now["samples"]["coarse"])
    summaries = {}
    for side, _ in r.front.SIDES:
        pairs = [(u, v) for u, v in zip(rows, original) if u["side"] == side]
        require(len(pairs) == profiles[64]["screen"]["frames"], "common epoch count")
        if not pairs:
            continue
        summary = widths.summarize([u for u, _ in pairs])
        changes = {}
        for k in rows[0]["samples"]:
            if k == "coarse":
                continue
            values = [(u["samples"][k][1], v["samples"][k][1]) for u, v in pairs]
            changes[k] = widths.stats([x-y if x is not None and y is not None else None
                                       for x, y in values])
        summary["paired_minus_original_gap"] = changes
        summaries[side] = summary
    return dict(rows=rows, summaries=summaries, sample_columns=["joint", "gap", "pressure_gap"])


def review(directory, through):
    import fast
    meta, _ = replay.read(directory/"provenance.json")
    inventory(meta, (p.name for p in directory.iterdir() if p.name != "provenance.json"), through)
    earlier, previous = {}, None
    for end in r.ENDS:
        if end >= through:
            break
        report, digest = replay.read(directory.parent/f"through-{end}.json")
        prior(report, meta, end, previous)
        earlier[end], previous = report, digest

    folder = BASE/"refine/rows"
    original = reference("rows/provenance")
    binary = r.inventory(original, (p.name for p in folder.glob("refine-*")), through)
    last = None
    for end in r.ENDS:
        if end > through:
            break
        saved = reference(f"through-{end}")
        r.prior(saved, original, end, last)
        last = PINS[f"through-{end}"]

    coarse = replay.reference("relaxed")[:2*through+1]
    states, profiles = {64: coarse}, {64: r.measure(coarse, 384)}
    widths.identical(saved["reference_profiles"], profiles[64])
    cases, heating, starts = {}, {}, set()
    scalar = m.field
    with replay.evaluator(fast.field):
        for clock in r.CLOCKS:
            ref, start, _ = replay.release(folder, original, binary, clock, through)
            native = [s for s, _, _ in replay.records(ref["relaxed"], "relaxed", r.N, clock, through)]
            old = saved["cases"][r.key("relaxed", clock, through)]
            widths.identical(old["profiles"], r.measure(native, clock))
            raw, initial, prefixes = release(directory, meta, clock, through, ref["smooth"], earlier)
            require(initial == start == old["initial_sha256"], "matched opening state")
            starts.add(initial)
            name = key(clock, through)
            job = meta["runs"][name]
            observer = Observer()
            item, series = replay.audit(raw, "paired", clock, through, scalar, coupled=observer)
            item.update(archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"],
                        initial_sha256=initial, prefix_sha256=prefixes,
                        response=response(native, series, observer.rows, coarse, clock, through))
            cases[name], states[clock], profiles[clock] = item, series, item["profiles"]
            if through == 98:
                smooth = [s for s, _, _ in replay.records(ref["smooth"], "smooth", r.N, clock, 98)]
                heating[str(clock)] = r.thermal(smooth[-1], series[-1])
            del raw, ref, native
    require(len(starts) == 1, "initial records across clocks")
    clocks = replay.paired(states[384], states[768], 2,
                           (profiles[384]["screen"], profiles[768]["screen"]))
    return dict(through=through, binary=BINARY, revision=SOURCE, prior_sha256=previous,
                native_pins=PINS, cases=cases, heating=heating, time=clocks,
                physical_intervals=common(states, profiles, through), passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=r.ENDS, required=True, type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows, args.through), sort_keys=True, allow_nan=False,
                         separators=(",", ":")))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error) as exc:
        parser.exit(1, f"invalid coupled comparison: {exc}\n")
