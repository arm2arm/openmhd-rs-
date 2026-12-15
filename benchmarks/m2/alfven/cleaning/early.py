"""Bind early scalar inputs to both B01 builds and the verified wave history."""
import argparse
import json
from pathlib import Path

from archive import CASES, DEFAULT
from chain import LABELS, verified_prefix
from replay import BINARY, SOURCE, identity, require, sha


STRICT = ("19e7b334d5b824966fcfe7ea9f3287b7462bf82b703c63ca35985472a9e4c158",
          "2f128c8e82e20cbf88b63c7695e37e3282e5bdfe1cc5aa0eea0d060a02ed4df7")
CHANGE = DEFAULT.parent/"c02-b01-rounded-chart-restart-20261206"/"verification.json"
PIN = "778549ae8da87d5524c297b190b2f98a056d5725e15724fc9f6f34340daa11f7"
END = 36


def case_for(frame, label, n, transition):
    """The W10 input is the reviewed rebound W9 state, with a different seal."""
    require(type(n) is int and 1 <= n <= END and label in LABELS, "frame range")
    wave, boost = label.split("-")
    current = frame["windows"][n-1]
    require(frame["wave"] == wave and frame["boost"] == int(boost)
            and current["window"] == n and current["checkpoint"]["bytes"] == 82500,
            "window, label or checkpoint")
    before = frame["windows"][n-2] if n > 1 else None
    parent = before["checkpoint"]["sha256"] if before else None
    if n == 10:
        migration = transition["native_preflight"]["parents"][label]
        require(migration["old_checkpoint"] == before["checkpoint"]
                and migration["prior_review"] == before["review"]["sha256"]
                and migration["old_source"] == STRICT[0] and migration["source"] == SOURCE
                and migration["new_checkpoint"]["bytes"] == 82500
                and transition["native_jobs"][wave][label] == current["job"],
                "different chart transition")
        parent = migration["new_checkpoint"]["sha256"]
    if n > 32:
        require(current["parent_checkpoint"] == parent
                and current["parent_review"] == before["review"]["sha256"], "post-quarter join")
    require(frame["family"]["catalog_sha256"] == frame["rounded_family"]["catalog_sha256"]
            and frame["family"]["binary"] == STRICT[1] and frame["rounded_family"]["binary"] == BINARY,
            "solver or catalogue change")
    return dict(window=n, job=current["job"], catalog=frame["family"]["catalog_sha256"],
                parent=parent, checkpoint=current["checkpoint"]["sha256"], native=current["native_sha256"],
                intervals=current["accepted_steps"])


def manifest():
    frames, _ = verified_prefix(END)
    change, last = CHANGE.read_bytes(), (DEFAULT/"cases.json").read_bytes()
    require(sha(change) == PIN and sha(last) == CASES, "transition or W36 manifest changed")
    transition, existing = json.loads(change), json.loads(last)
    cases = {n: {label: case_for(frames[label], label, n, transition) for label in LABELS}
             for n in range(1, END+1)}
    require({k: dict(v, window=END) for k, v in existing.items()} == cases[END], "W36 anchor")
    return cases, frames


def check_state(raw, digest, family):
    require(sha(raw) == digest and identity(raw) == family, "wrong original state or build")


def check_parent(raw, earlier, case):
    n = case["window"]
    require(n > 1, "initial case has no checkpoint")
    check_state(raw, case["parent"], STRICT if n < 10 else (SOURCE, BINARY))
    if n == 10:
        require(identity(earlier) == STRICT and raw[:64] == earlier[:64]
                and raw[96:104] == earlier[96:104] and raw[136:-32] == earlier[136:-32],
                "state changed in chart migration")
    else:
        require(raw == earlier, "parent changed")


def check_sources(root, locations, cases, frames):
    """Check original staged inputs. The local locator cannot select a job or supply a digest."""
    root = root.resolve(strict=True)
    require(set(locations) == {(label, n) for label in LABELS for n in cases}, "source inventory")
    counts = dict(checkpoints=0, reviews=0, recovered=0, parents=0, transitions=0)
    for label in LABELS:
        previous = None
        for n in range(1, END+1):
            case = cases[n][label]
            site = (root/locations[label, n]).resolve(strict=True)
            require(site.is_relative_to(root), "outside archive")
            source, out = site/"inputs", site/"runs"/case["job"]
            require(sha((source/"catalog.txt").read_bytes()) == case["catalog"]
                    and json.loads((out/"result.json").read_bytes())["stdout_sha256"] == case["native"],
                    "catalogue or native receipt")
            rows = frames[label]["windows"]
            state = (out/"checkpoint.bin").read_bytes()
            check_state(state, case["checkpoint"], STRICT if n < 10 else (SOURCE, BINARY))
            counts["checkpoints"] += 1
            if previous is not None:
                check_parent((source/"parent.bin").read_bytes(), previous, case)
                require(sha((source/"parent-review.json").read_bytes()) == rows[n-2]["review"]["sha256"],
                        "missing parent review")
                counts["parents"] += 1
                counts["transitions"] += n == 10
            previous = state
            if (label, n, case["job"]) == ("standing-2", 32, "1483"):
                # verified_prefix already checks the separate job 2011 and
                # the retained native identity. W33 checks the actual bytes.
                counts["recovered"] += 1
                continue
            receipt = json.loads((out/"verified.json").read_bytes())
            require(receipt["passed"] is True and receipt["review"] == rows[n-1]["review"]
                    and receipt["checkpoint"] == rows[n-1]["checkpoint"], "different frame review")
            counts["reviews"] += 1
    require(counts == dict(checkpoints=216, reviews=215, recovered=1, parents=210, transitions=6),
            "complete evidence")
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--root", type=Path)
    cli.add_argument("--locations", type=Path, help="local list of relative case directories by label and window")
    args = cli.parse_args()
    data, frames = manifest()
    if args.root is not None or args.locations is not None:
        require(args.root is not None and args.locations is not None, "both archive arguments required")
        records = json.loads(args.locations.read_bytes())["records"]
        require(len(records) == END*len(LABELS), "duplicate or missing locations")
        paths = {(v["label"], v["window"]): v["root"] for v in records}
        print(check_sources(args.root, paths, data, frames))
    for n, rows in data.items():
        folder = args.output/str(n)
        folder.mkdir(parents=True, exist_ok=False)
        (folder/"cases.json").write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n")
