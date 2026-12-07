"""Compare exact generator and periodic-chart words across reviewed C02 runs."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from checkpoint_pair_data import file_pin
from review_initial import require
from slurm_checkpoint_window_pair import invariant, reviewed_window


def geometry_prefix(root, run, end_tick):
    _, native, review, pin = reviewed_window(root, run)
    path = root / run["directory"] / "output/stdout.gz"
    require(file_pin(path) == native["compression"], "original compressed native trace")
    ticks = [0, *(ledger["last"] for ledger in review["ledgers"])]
    owners = native["case"]["n"] ** 3
    states = {}
    with gzip.open(path, "rb") as stream:
        for line in stream:
            if not line.startswith(b"SNAPSHOT "):
                continue
            tag = line.split()
            step, count, faces = map(int, tag[1:4])
            require(len(tag) == 5 and step == len(states) and count == owners and faces > 0,
                    "ordered original snapshot headers")
            keys = {}
            for _ in range(count + 2 * faces):
                row = stream.readline()
                if row.startswith(b"CELL "):
                    words = row.split(maxsplit=8)
                    require(len(words) == 9 and words[1] not in keys, "one native geometry row per owner")
                    keys[words[1]] = tuple(words[2:8])
                else:
                    require(row.startswith(b"POLYGON "), "complete original polygon rows")
            require(stream.readline() == f"END_SNAPSHOT {step}\n".encode() and len(keys) == owners,
                    "complete selected snapshot")
            tick = ticks[step]
            geometry = tuple(sorted(keys.items()))
            states[tick] = (tag[4], geometry)
            if tick >= end_tick:
                break
    require(max(states) == end_tick, "same selected accepted endpoint")
    return native, review, pin, states


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--coarse-steps", type=int, default=8)
    args = parser.parse_args()
    lower, upper = json.loads(args.plan.read_bytes())["runs"]
    _, _, prior, _ = reviewed_window(args.root, lower)
    require(0 < args.coarse_steps <= prior["intervals"], "bounded prefix of the verified coarse trajectory")
    end = prior["ledgers"][args.coarse_steps-1]["last"]
    cn, cr, co, coarse = geometry_prefix(args.root, lower, end)
    fn, fr, fo, fine = geometry_prefix(args.root, upper, end)
    require(coarse.keys() <= fine.keys() and invariant(cn["case"]) == invariant(fn["case"])
            and cr["clock"] == fr["clock"] and co["checkpoint_sha256"] != fo["checkpoint_sha256"],
            "same initial geometry and clock, with distinct evolved refinements")
    rows = []
    for tick in coarse:
        ctime, cm = coarse[tick]
        ftime, fm = fine[tick]
        require(ctime == ftime and [row[0] for row in cm] == [row[0] for row in fm],
                "common physical time and persistent owner inventory")
        winding_equal = sum(a[1][:3] == b[1][:3] for a, b in zip(cm, fm))
        position_equal = sum(a[1][3:] == b[1][3:] for a, b in zip(cm, fm))
        key_bytes = b"\n".join(b" ".join((owner, *words)) for owner, words in cm)
        rows.append(dict(tick=tick, coarse_geometry_sha256=hashlib.sha256(key_bytes).hexdigest(),
                         windings_equal=winding_equal, positions_equal=position_equal, exact_key=cm == fm))
    print(json.dumps(dict(jobs=[lower["job"], upper["job"]], levels=[lower["level"], upper["level"]],
        native_trace_pins=[cn["compression"], fn["compression"]], reviewed_inputs=[co, fo],
        candidate_hours_not_measured=True, selected_coarse_intervals=args.coarse_steps,
        coarse_snapshots=len(coarse), fine_snapshots=len(fine), matched_keys=sum(row["exact_key"] for row in rows),
        clock=cr["clock"], rows=rows), sort_keys=True))


if __name__ == "__main__":
    main()
