"""Record and verify where a Slurm MPI step launched its ranks."""

from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import socket
import sys


PREFIX = "openmhd-slurm-placement "


def placements(log, case, repetitions=None):
    expected_repetitions = set(range(case["repeats"]) if repetitions is None else repetitions)
    expected_nodes = case["slurm_nodes"]
    ranks = case["ranks"]
    threads = case["threads"]
    if (ranks < 1 or threads < 1 or not expected_nodes
            or len(set(expected_nodes)) != len(expected_nodes) or ranks % len(expected_nodes)
            or case["writer_node"] not in expected_nodes):
        raise ValueError("invalid Slurm placement plan")
    records = {rep: {} for rep in expected_repetitions}
    for line in log.splitlines():
        if not line.startswith(PREFIX):
            continue
        row = json.loads(line[len(PREFIX):])
        rank, rep = row["rank"], row["repetition"]
        if rep not in records or not 0 <= rank < ranks or rank in records[rep]:
            raise ValueError("missing or duplicate Slurm rank placement")
        records[rep][rank] = row
    per_node = Counter({node: ranks // len(expected_nodes) for node in expected_nodes})
    for rows in records.values():
        if set(rows) != set(range(ranks)) or Counter(row["node"] for row in rows.values()) != per_node:
            raise ValueError("Slurm ranks did not occupy the registered nodes")
        if rows[0]["node"] != case["writer_node"]:
            raise ValueError("rank zero did not run on the node holding the output directory")
        occupied = defaultdict(set)
        hosts = defaultdict(set)
        for row in rows.values():
            cpus = row["cpus"]
            node = row["node"]
            if (len(cpus) != threads or len(set(cpus)) != threads
                    or any(type(cpu) is not int or cpu < 0 for cpu in cpus)
                    or occupied[node].intersection(cpus)):
                raise ValueError("Slurm ranks did not launch on distinct CPUs")
            occupied[node].update(cpus)
            if not row["hostname"]:
                raise ValueError("missing hostname for a Slurm rank")
            hosts[node].add(row["hostname"])
        if any(len(names) != 1 for names in hosts.values()) or len(set.union(*hosts.values())) != len(expected_nodes):
            raise ValueError("Slurm node names do not identify distinct operating system hosts")
    return {rep: [rows[rank] for rank in sorted(rows)] for rep, rows in records.items()}


if __name__ == "__main__":
    repetition, writer, scratch, executable, *arguments = sys.argv[1:]
    rank = int(os.environ["SLURM_PROCID"])
    node = os.environ["SLURMD_NODENAME"]
    if rank == 0 and (node != writer or not Path(scratch).is_dir()):
        raise ValueError("rank zero must launch on the node holding the output directory")
    print(PREFIX + json.dumps(dict(repetition=int(repetition), rank=rank, node=node,
                                   hostname=socket.gethostname(), cpus=sorted(os.sched_getaffinity(0))),
                              sort_keys=True), file=sys.stderr, flush=True)
    os.execv(executable, [executable, *arguments])
