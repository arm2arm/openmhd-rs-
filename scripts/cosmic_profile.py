#!/usr/bin/env python3
"""Read one complete cosmic-box-mpi profile, including shared-memory placement."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(text):
    attrs = {key: {} for key in ("DOMAIN", "PEAK", "TEAM", "BALANCE")}
    phases = defaultdict(dict)
    for line in text.splitlines():
        if not line.startswith("MPI_"):
            continue
        row = line.split(maxsplit=9)
        kind = row[0][4:]
        if kind == "PHASE":
            require(len(row) == 10, "phase format")
            rank, n, elapsed, calls, comm, sent, got, reduced = map(int, row[1:9])
            phase = phases[row[9]]
            require(rank not in phase and n > 0 and min(rank, elapsed, calls, comm, sent, got, reduced) >= 0,
                    "phase counters")
            phase[rank] = (n, elapsed, calls, comm, sent, got, reduced)
        elif kind in attrs:
            require(len(row) == (6 if kind == "DOMAIN" else 3), "profile format")
            rank = int(row[1])
            require(rank >= 0 and rank not in attrs[kind], "duplicate or invalid rank")
            if kind == "BALANCE":
                require(row[2] in ("Measured", "Counted", "CountedSinglePass"), "balance")
                value = row[2]
            elif kind == "DOMAIN":
                value = tuple(map(int, row[2:]))
            else:
                value = int(row[2])
                require(value >= int(kind == "TEAM"), "memory or threads")
            attrs[kind][rank] = value

    size = len(attrs["DOMAIN"])
    ranks = set(range(size))
    require(size and all(set(values) == ranks for values in attrs.values()), "incomplete rank set")
    require(len(set(attrs["BALANCE"].values())) == 1, "mixed policies")
    domains = defaultdict(list)
    for rank in sorted(ranks):
        count, leader, local, extent = attrs["DOMAIN"][rank]
        require(count == size and 0 <= leader <= rank and local >= 0 and extent > 0, "domain size")
        domains[leader].append(rank)
    for leader, members in domains.items():
        require(leader == members[0], "domain leader")
        for j, rank in enumerate(members):
            require(attrs["DOMAIN"][rank][2:] == (j, len(members)), "domain membership")

    require("all" in phases, "missing driver")
    output = {}
    for name, rows in phases.items():
        require(set(rows) == ranks, "incomplete phase "+name)
        n, elapsed, calls, comm, sent, got, reduced = zip(*rows.values(), strict=True)
        if name == "all":
            require(min(n) == max(n) == 1 and sum(sent) == sum(got), "unbalanced driver")
        output[name] = dict(min_calls=min(n), max_calls=max(n), max_ns=max(elapsed),
                            max_over_mean=max(elapsed)*size/sum(elapsed) if sum(elapsed) else None,
                            max_peer_ns=max(comm), max_peer_calls=max(calls),
                            sent_bytes=8*sum(sent), received_bytes=8*sum(got),
                            reduced_words_by_rank=sum(reduced))
    peak = attrs["PEAK"].values()
    return dict(ranks=size, domains=list(domains.values()), balance=attrs["BALANCE"][0],
                threads=[attrs["TEAM"][k] for k in range(size)],
                peak_rank_bytes=max(peak) if min(peak) else None, phases=output)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    try:
        result = read(parser.parse_args().log.read_text())
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, ValueError) as error:
        sys.exit(f"invalid MPI profile ({error})")
