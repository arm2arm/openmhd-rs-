"""Reproduce the intervention windows without publishing message bodies or actor IDs."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = "06e7300112cfc8618f83dab0951f4be5394245b8"
EVENTS = {
    "2026-11-08 11:24:47": ("Remote tests", "move tests to reana"),
    "2026-11-09 11:16:44": ("Method guidance", "opapers on AREPO"),
    "2026-11-11 11:53:56": ("Parallel campaigns", "in separate reana workflows"),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT, text=True, encoding="utf-8"
    )


def inputs():
    # The remote reducer needs only these three already public excerpts.
    matches = []
    date = stamp = None
    for line in git("show", SNAPSHOT + ":prompt.md").splitlines():
        if line.startswith("## "):
            date = line[3:]
            stamp = None
        elif date and line.startswith("**"):
            stamp = date + " " + line[2:10]
        elif date and stamp in EVENTS and line.startswith("> "):
            phrase = EVENTS[stamp][1]
            if phrase in line:
                matches.append([stamp, phrase])
    return dict(
        events=matches,
        commits=git("log", "--format=%H %ct %P", SNAPSHOT).splitlines(),
        first=git("rev-list", "--first-parent", SNAPSHOT).splitlines(),
    )


def reduce_history(events, commits, first):
    require(events == [[t, p] for t, (_, p) in EVENTS.items()], "intervention timestamps")
    nodes = {}
    for line in commits:
        rev, timestamp, *parents = line.split()
        require(re.fullmatch("[0-9a-f]{40}", rev) and rev not in nodes, "duplicate or invalid ID")
        nodes[rev] = int(timestamp), parents
    seen = set()
    todo = [SNAPSHOT]
    while todo:
        rev = todo.pop()
        require(rev in nodes, "incomplete graph")
        if rev not in seen:
            seen.add(rev)
            todo.extend(nodes[rev][1])
    require(len(nodes) == len(seen) == 2657, "unexpected graph inventory")
    chain = [SNAPSHOT]
    while nodes[chain[-1]][1]:
        chain.append(nodes[chain[-1]][1][0])
        require(len(chain) <= len(seen), "cycle")
    require(chain == first, "first-parent mismatch")
    trunk = set(chain)
    subsets = [list(nodes), [r for r in nodes if len(nodes[r][1]) > 1], trunk]
    require(len(subsets[1]) == 292, "merge inventory")
    clocks = [[nodes[r][0] for r in group] for group in subsets]
    daily = [Counter(datetime.fromtimestamp(t, timezone.utc).date().isoformat()
                     for t in times) for times in clocks]
    counts = {d: [c[d] for c in daily] for d in sorted(daily[0])}
    windows = {}
    for label in EVENTS:
        t = int(datetime.fromisoformat(label).replace(tzinfo=timezone.utc).timestamp())
        windows[label] = {
            str(h): [pair_counts(times, t, h * 3600) for times in clocks] for h in (12, 24, 48)
        }
    return {"snapshot": SNAPSHOT, "daily": counts, "windows": windows}


def pair_counts(times, t, width):
    return [sum(t - width <= x < t for x in times), sum(t <= x < t + width for x in times)]
