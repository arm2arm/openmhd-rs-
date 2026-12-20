"""Audit the serial, pending, resumed and injected-failure logs of the Lloyd comparison."""
import hashlib
import json
import math
from pathlib import Path
import sys
import zipfile

# Keep the original read-only cross-build checkpoint comparison.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "m4/moving-bins/owners/scaling/compact"))
from compare_checkpoints import compare, require

SOURCE = "5500d46640fffe9344dde04f4954f8529569c10f"
CONTROL = "4004c9063c502e1fed37d0f8ff13b3a122f17e00"
ARCHIVE = Path(__file__).resolve().parents[3] / "tests/reference/m3_flux_witness" / SOURCE[:10] / "openmpi.zip"
ARCHIVE_SHA = "8d6dfa9af7d017e2269bb4a791b66493f3e68c0cc6f6a720883d8d914d5f8c34"


def rows(folder, rank, kind, extension="log"):
    lines = (folder / f"run-{rank}.{extension}").read_text().splitlines()
    result = [s.split() for s in lines if s.startswith(kind + " ")]
    require(all(line[1] == str(rank) for line in result), f"misrouted {kind}")
    return result


def trace(folder, rank, ref, offset, length):
    data = rows(folder, rank, "TICK", "txt")
    require(len(data) == length, "tick count")
    for step, row in enumerate(data, 1):
        require(len(row) == 20 and int(row[2]) == step, "clock")
        require(all(math.isfinite(float(x)) for x in row[8:19]), "finite diagnostics")
        require(min(map(float, row[14:16])) > 0, "positivity")
        for value, limit in zip(row[16:19], (1e-12, 1e-10, 1e-9)):
            require(0 <= float(value) <= limit, "GCL, budget or projection")
        if ref:
            require(row[8:] == ref[offset + step - 1][8:], "serial state or diagnostic")
    require(data[-1][-1] == hashlib.sha256((folder / "checkpoint").read_bytes()).hexdigest(),
            "file differs from last tick")
    return data


def replay(root, side, ranks):
    serial, old, prefix, resume = (root / f"{name}{side}" for name in
                                    ("serial", "old", "prefix", "restart"))
    ref = trace(serial, 0, None, 0, 16)
    previous = trace(old, 0, None, 0, 16)
    old_prefix, old_resume = (root / f"prior-{name}{side}" for name in ("prefix", "restart"))
    require([r[:-1] for r in ref] == [r[:-1] for r in previous], "old trajectory")
    binary = (serial / "binary.sha").read_text().strip()
    require(all((d / "binary.sha").read_text().strip() == binary for d in (prefix, resume)),
            "inconsistent driver")
    data = (serial / "checkpoint").read_bytes()
    old_binary = (old / "binary.sha").read_text().strip()
    require(all((d / "binary.sha").read_text().strip() == old_binary for d in (old_prefix, old_resume)),
            "inconsistent control driver")
    matched = compare((old / "checkpoint").read_bytes(), data, old_binary, binary)
    require(data == (resume / "checkpoint").read_bytes(), "changed restart file")
    require((old / "checkpoint").read_bytes() == (old_resume / "checkpoint").read_bytes(),
            "changed control restart file")
    pending_bytes = compare((old_prefix / "checkpoint").read_bytes(),
                            (prefix / "checkpoint").read_bytes(), old_binary, binary)
    for folder, control, size, offset, ticks in ((prefix, old_prefix, 2, 0, 2),
                                                (resume, old_resume, ranks, 2, 14)):
        histories = [trace(folder, r, ref, offset, ticks) for r in range(size)]
        for r, history in enumerate(histories):
            before = trace(control, r, previous, offset, ticks)
            require([v[:-1] for v in history] == [v[:-1] for v in before], "matched MPI ranks")
        for i in range(ticks):
            for col in (3, 4):
                require(sum(int(h[i][col]) for h in histories) == int(ref[offset+i][col]),
                        "local cell inventory")
    pending = 0
    peak = 0
    incoming = 0
    coverage = [0] * 4
    costs, control_costs = [], []
    prior_incoming = 0
    for rank in range(ranks):
        [restart] = rows(resume, rank, "RESTART")
        [owner] = rows(resume, rank, "RESUME", "txt")
        [parent] = rows(resume, rank, "PARENT")
        require(int(restart[2]) == ranks-1 and parent[2] == "1", "reader or geometry audit")
        pending += int(owner[3])
        for folder, records in ((resume, costs), (old_resume, control_costs)):
            [cost] = rows(folder, rank, "COST")
            records.append(dict(seconds=float(cost[2]), peak_kib=int(cost[3]), received=int(cost[5])))
        counts = rows(resume, rank, "LLOYDFLUX")
        previous_counts = rows(old_resume, rank, "LLOYDFLUX")
        blocks = rows(resume, rank, "FLUXBLOCKS")
        require(len(counts) == len(blocks) == len(previous_counts) == 4, "four synchronizations")
        for i, (count, block) in enumerate(zip(counts, blocks)):
            step, own, got, total, received = map(int, count[2:])
            require(count[:-1] == previous_counts[i][:-1], "unchanged flux producers")
            old_received = int(previous_counts[i][-1])
            require(old_received == (120*(ranks-1) + 72*got if rank == 0 else 0), "old flux bytes")
            prior_incoming += old_received
            stamp, rounds, kept, packet = map(int, block[2:])
            require(stamp == step == 4*i+2, "wrong synchronized tick")
            faces = int(ref[step+1][12])
            require(total == faces == {4: 537, 8: 4061}[side], "face census")
            require(rounds == (faces+511)//512, "block count")
            require(0 <= own <= total and 0 <= kept <= 512, "row bounds")
            coverage[i] += own
            if rank == 0:
                require(own + got == total and kept == 512, "writer rows")
                require(received == 120*(ranks-1)*rounds + 72*got, "incoming face bytes")
                require(packet == 120*ranks + 72*kept, "writer packet bytes")
                peak = max(peak, packet)
                incoming += received
            else:
                require(got == received == 0 and kept <= own and packet == 120 + 72*kept,
                        "producer packet bytes")
    require(coverage == [faces]*4 and pending == int(ref[1][4]) == {4: 32, 8: 128}[side], "coverage")
    require(incoming - prior_incoming == 4*(rounds-1)*(ranks-1)*120, "additional envelope bytes")
    return dict(side=side, ranks=ranks, pending=pending, faces=faces, rounds=rounds,
                sealed_peak=peak, previous_sealed=120*ranks+72*faces,
                flux_received=incoming, extra_flux_received=incoming-prior_incoming,
                cross_build_bytes=matched, final=hashlib.sha256(data).hexdigest(),
                pending_bytes=pending_bytes, binary=binary, costs=costs, control_costs=control_costs)


def main(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    require(manifest["source"] == SOURCE and manifest["control"] == CONTROL, "source")
    require(len(manifest["jobs"]) == len(set(manifest["jobs"].values())) == 13, "job count")
    for side in (4, 8):
        require((root / f"old{side}" / "binary.sha").read_text().strip() ==
                manifest["control_executable"], "control identity")
        require((root / f"serial{side}" / "binary.sha").read_text().strip() ==
                manifest["executable"], "candidate identity")
        for label in ("restart", "prior-restart"):
            placement = manifest["placements"][f"{label}{side}"]
            nodes = [node for node, _ in placement]
            require(sorted(nodes) == [0]*(side//2) + [1]*(side//2), "two-node placement")
    for rank in range(4):
        for tag in ("SLOPEFAULTS", "LLOYDFAULTS", "STENCILFAULTS"):
            [line] = rows(root / "fault4", rank, tag, "txt")
            require("retry" in line, "fault recovery")
    print(json.dumps([replay(root, 4, 4), replay(root, 8, 8)], indent=2, allow_nan=False))


if __name__ == "__main__":
    require(hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA, "archive checksum")
    with zipfile.ZipFile(ARCHIVE) as archive:
        main(zipfile.Path(archive))
