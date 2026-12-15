"""Audit all initial words, components, rounded witnesses and nested schedules."""
import argparse
from fractions import Fraction as F
from functools import lru_cache
import hashlib
from io import BytesIO
import json
import sys
from pathlib import Path

from two_contacts import arguments, components, key, literal, reference
from review_certified_refinements import face_key, read_clock, read_schedules, read_windows
from review_contact_path import minus, require, rounded
from review_event_initial import inspect_two_contacts
from review_single_moving_site import check_boundary, compare, nearby, positive_at_rounded_witness
from s20_reference import encode, exact, ZERO


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_prefix(stream, data):
    line = stream.readline
    initial = b"".join(line() for _ in range(131))
    summary = inspect_two_contacts(data, initial)
    duration = exact(data["dt"])
    owners = {r["id"].encode() for r in data["sites"]}
    ticks, witnesses, by_face = read_clock(line, duration, owners)
    rows = []

    def remember():
        row = line()
        rows.append(row.split())
        return row

    windows = read_windows(remember, by_face, ticks, duration)
    return initial, summary, ticks, witnesses, by_face, windows, rows


def check_components(data, ticks, by_face, rows, geometry):
    derived, fixed, paths = geometry
    require(set(derived) == set(by_face), "complete independent face census")
    require(all(len(derived[face][0][0]) == len(times) for face, times in by_face.items()),
            "independent positive component counts")
    duration = exact(data["dt"])
    motions = {owner: (x, tuple(q/duration for q in v)) for owner, (x, v) in paths.items()}

    @lru_cache(maxsize=None)
    def poses(elapsed):
        points = {peer: tuple(rounded(x + rounded(v*elapsed)) for x, v in zip(start, velocity))
                  for peer, (start, velocity) in motions.items()}
        a, b = points.values()
        require(all(0 < x < 1 for p in points.values() for x in p)
                and nearby(minus(a, b), ZERO) is None, "separated rounded moving sites")
        return points

    @lru_cache(maxsize=None)
    def influencing(owner, elapsed):
        near = [peer for peer, p in poses(elapsed).items()
                if nearby(minus(p, fixed[owner]), ZERO) is not None]
        require(len(near) <= 1, "overlapping rounded moving sites")
        return near[0] if near else None

    births = deaths = transient = 0
    for row in rows:
        face = face_key(row[1:6])
        component, bits, a, b, c, d = map(int, row[6:])
        lo, hi, starts, ends = derived[face][0][0][component]
        check_boundary(lo, a, b, 1 << bits)
        check_boundary(hi, c, d, 1 << bits)
        tag = F(by_face[face][component], ticks)
        elapsed = rounded(duration * tag)
        require(all(compare(lo, t) < 0 and compare(hi, t) > 0 for t in (tag, elapsed/duration)),
                "independent exact and rounded-time witness")
        for record in derived[face]:
            _, owner, _, direction, _ = record
            peer = influencing(owner, elapsed)
            require(direction == 1 or peer in face[:2], "absent or different moving neighbour")
            if peer is not None:
                positive_at_rounded_witness([record], fixed, *motions[peer], elapsed)
        births += int(compare(lo, F(0)) > 0)
        deaths += int(compare(hi, F(1)) < 0)
        transient += int(not starts and not ends)
    return dict(interior_births=births, interior_retirements=deaths, transient=transient)


def inspect(data, raw, geometry):
    stream = BytesIO(raw)
    initial, summary, ticks, witnesses, by_face, windows, rows = read_prefix(stream, data)
    prefix_sha = digest(raw[:stream.tell()])
    schedules = read_schedules(stream.readline, ticks, witnesses, windows)
    require(not stream.read(), "extra clock output")
    counts = check_components(data, ticks, by_face, rows, geometry)
    target_ticks = [by_face[key(data, j)][0] for j in range(2)]
    require(target_ticks[0] < target_ticks[1], "ordered distinct transient witnesses")
    return dict(ticks=ticks, target_ticks=target_ticks, initial=summary, initial_sha256=digest(initial),
                prefix_sha256=prefix_sha, schedules=schedules, faces=len(by_face), components=len(rows),
                guarded=sum(w != (0, ticks) for w in windows), rounded_witnesses=len(rows), **counts)


def check_run(native, raw, binary, params, args_sha):
    require(type(native["status"]) is int and native["status"] == 0
            and native["binary"] == binary and native["clock"] == digest(raw)
            and native["arguments"] == args_sha and native["params"] == params,
            "successful native run with pinned executable, arguments and raw clock")


def controls(data, raw, geometry, native, binary, params, args_sha):
    lines = raw.splitlines(keepends=True)
    index = next(i for i, x in enumerate(lines) if x.startswith(b"REFINEMENT_WINDOW "))
    field = lines[index].split()
    field[8:10] = [b"1", b"1"]
    for i, value in ((131, b""), (132, lines[132].replace(lines[132].split()[1], b"unknown", 1)),
                     (index, b" ".join(field)+b"\n"), (-1, b"REFINEMENT_SCHEDULE 10 1 1\n"),
                     (2, lines[2].replace(lines[2].split()[2], b"0000000000000000", 1))):
        changed = lines.copy()
        changed[i] = value
        try:
            inspect(data, b"".join(changed), geometry)
        except ValueError:
            continue
        raise ValueError(f"mutation accepted at line {i}")
    for change in (dict(status=1), dict(arguments=""), dict(binary=""), dict(clock="")):
        try:
            check_run(dict(native, **change), raw, binary, params, args_sha)
        except ValueError:
            continue
        raise ValueError(f"invalid receipt accepted {change}")


def review(folder, binary, params, test=False):
    data = literal()
    pins = {}
    for name, value in (("literal", data), ("arguments", arguments(data)), ("reference", reference(data))):
        artifact = (folder/"reference"/(name+".json")).read_bytes()
        require(artifact == encode(value), "recomputed " + name)
        pins[name] = digest(artifact)
    native = json.loads((folder/"native.json").read_bytes())
    raw = (folder/"clock.raw").read_bytes()
    check_run(native, raw, binary, params, pins["arguments"])
    geometry = components(data)
    result = inspect(data, raw, geometry)
    if test:
        controls(data, raw, geometry, native, binary, params, pins["arguments"])
    return dict(schema="m2c-two-contact-clock-review-v1", inputs=pins, native=native,
                clock_verified=True, **result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("binary_sha256")
    cli.add_argument("--controls", action="store_true")
    cli.add_argument("--limits", nargs=4, default=["120000", "100000", "50000000", "128"])
    args = cli.parse_args()
    result = review(args.folder, args.binary_sha256,
                    ["--two-contacts", "--certify-event-windows", *args.limits], args.controls)
    sys.stdout.buffer.write(encode(result))
