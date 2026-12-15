"""Compare Lloyd prediction variants in matched allocations."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"scaling"/"synchronized"))
from sync_run import CASES, capture as basic, checked, profile, require, sha


SOURCE = "0f57653762d9fdbea5b13a9491b7b3251f740e9c"
LOCAL_SOURCE = "12ffa3d0e151f10da0e3fc2fc9ed4a7703d141b7"
PROOF_SOURCE = "dd4d3486988e51ec4950f3558c46c1cee5901783"
PROBE = "COMPACT {} mismatch checksum generation path drift rollback retry"
ORDER = {"gas": ["serial"], "s8": ["serial"], "prefix": ["prefix"], "restart": ["restart"],
         "irregular": ["sync", "compact"], "small": ["compact", "sync"]}

PROOF_ORDER = {**ORDER, "irregular": ["compact", "owners"], "small": ["owners", "compact"]}
LOCAL_ORDER = {**ORDER, "irregular": ["owners", "local"], "small": ["local", "owners"]}
LOCAL_PROBE = PROBE.replace("COMPACT", "LOCAL")
PROOF_PROBE = PROBE.replace("COMPACT", "PROOFS")


def capture(folder, tag, rank, nodes):
    report = basic(folder, tag, rank, nodes)
    lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
    report["diagnostics"].extend(v for v in lines if v.startswith(("WINDOW ", "CLIP ", "LLOYD ")))
    return report


def synced(tag):
    return "sync" if tag in ("compact", "owners", "local") else tag


def geometry(tag, part, openings, item):
    """Count complete and incident catalogues across both predictions at each opening."""
    ranks = part["ranks"]
    local = tag != "owners"
    compared, loads = [], []
    for rank, record in enumerate(part["reports"]):
        rows = [s.split() for s in record["diagnostics"] if s.startswith("LLOYD ")]
        require(len(rows) == len(openings), "Lloyd row count")
        faces, cells, imported, traffic = [], [], [], []
        totals = []
        for row, step in zip(rows, openings, strict=True):
            require(len(row) == 8 and row[:3] == ["LLOYD", str(rank), str(step)], "Lloyd step")
            n, f, full, halo, received = map(int, row[3:])
            require(n == (128//ranks if local else 128) and full > 0, "resident cells")
            if local:
                require(0 < f < full and 0 < halo <= 128-n and received > 16*halo, "incident faces")
            else:
                require(f == full and halo == received == 0, "replicated geometry")
            cells.append(n)
            faces.append(f)
            totals.append(full)
            imported.append(halo)
            traffic.append(received)
        compared.append(totals)
        loads.append([sum(cells), sum(faces), sum(imported), sum(traffic)])
    require(all(v == compared[0] for v in compared), "different face totals")
    if local and openings:
        total = sum(compared[0])
        require(total < sum(v[1] for v in loads) <= 2*total, "face multiplicity")
    item.update(global_faces=compared[0], resident_cells=[v[0] for v in loads],
                incident_faces=[v[1] for v in loads], imported=[v[2] for v in loads],
                peer_bytes=[v[3] for v in loads])
    item["prediction_bytes"] += sum(item["peer_bytes"])


def measure(case, tag, part, *, owner_proofs=False, local=False):
    """The actual receive counter includes every remote copy and framing."""
    trace, cuts, item = checked(case, synced(tag), part)
    if tag == "serial":
        return trace, None, item
    (work, _), _ = profile(synced(tag), part)
    ranks = part["ranks"]
    offset = 2 if tag == "restart" else 0
    count = {"prefix": 2, "restart": 14}.get(tag, 16)
    reduced = local or (owner_proofs and tag in ("prefix", "restart", "owners"))
    messages = ranks if reduced else 64
    motion = []
    inventories = []
    for rank, record in enumerate(part["reports"]):
        def rows(name):
            result = [s.split() for s in record["diagnostics"] if s.startswith(name+" ")]
            require(len(result) == count and all(r[:3] == [name, str(rank), str(i+1)]
                    for i, r in enumerate(result)), name+" clock")
            return result
        total = 0.
        inventory = []
        for tick, (body, drift) in enumerate(zip(rows("WINDOW"), rows("CLIP"), strict=True)):
            require(len(body) == 12 and len(drift) == 9
                    and all(0 <= float(x) < math.inf for x in body[9:]+drift[8:]), "timing")
            total += float(body[9])
            here, proofs, clips, size, paths, verdicts = map(int, body[3:9])
            if CASES[case][0] == 4 and (tick + offset) % 4 == 0:
                require((here, proofs, clips, paths, verdicts) ==
                        (128//ranks, 64//ranks, 128, 64, messages*33) and size > 0, "prediction coverage")
            else:
                require((here, proofs, clips, size, paths, verdicts) == (0,)*6, "unexpected opening")
            inventory.append((clips, size, paths, verdicts))
        motion.append(total)
        inventories.append(inventory)
    require(all(v == inventories[0] for v in inventories), "different opening totals")
    wires = sum((size+17*clips+16*ranks)*(ranks-1) for clips, size, _, _ in inventories[0] if clips)
    item.update(prediction_bytes=wires, motion_s=max(motion), wall_s=part["seconds"])
    if local:
        openings = [i+1 for i, (n, *_) in enumerate(inventories[0]) if n]
        if tag != "owners":
            require(all(size == n*216 for n, size, _, _ in inventories[0]), "moment bytes")
        geometry(tag, part, openings, item)
    if local or owner_proofs:
        # MpiLayout::packets charges emitted rows, regardless of how many
        # exact cell predicates a single summary contains. Coverage above
        # establishes the same nonempty, evenly split owners at each opening.
        path_rows = sum(messages//ranks for _, _, paths, _ in inventories[0] if paths)
        item["path_rows_per_rank"] = path_rows
        item["transport_rows"] = [row[-1] for row in work]
        require(all(count >= path_rows for count in item["transport_rows"]), "path row count")
        work = [(*row[:-1], row[-1]-path_rows) for row in work]
        item["path_bytes"] = sum((verdicts + 17*messages + 8*ranks)*(ranks-1)
                                 for _, _, paths, verdicts in inventories[0] if paths)
        item["path_checks"] = sum(paths for _, _, paths, _ in inventories[0])
    drift = [[s.split()[:8] for s in r["diagnostics"] if s.startswith("CLIP ")]
             for r in part["reports"]]
    return trace, (work, cuts, drift), item


def compare(case, results, *, owner_proofs=False, local=False):
    order = LOCAL_ORDER if local else PROOF_ORDER if owner_proofs else ORDER
    require(list(results) == order[case], "launch order")
    if case in ("small", "irregular"):
        tags = ("compact", "owners") if owner_proofs else ("sync", "compact")
        if local:
            tags = ("owners", "local")
        (left, old, a), (right, new, b) = (results[t] for t in tags)
        require(left == right, "different scientific history")
        require(old == new, "different cuts, allocation, drift work or ownership")
        if local:
            for field in ("global_faces", "path_checks", "path_bytes", "transport_rows"):
                require(a[field] == b[field], "changed " + field)
            saved = a["prediction_bytes"] - b["prediction_bytes"]
        elif owner_proofs:
            require(a["prediction_bytes"] == b["prediction_bytes"]
                    and a["path_checks"] == b["path_checks"], "changed prediction or path coverage")
            expected = 60 if case == "irregular" else 0
            require(all(x-y == expected for x, y in zip(a["transport_rows"], b["transport_rows"],
                                                        strict=True)), "transport row delta")
            saved = a["path_bytes"] - b["path_bytes"]
        else:
            saved = a["prediction_bytes"] - b["prediction_bytes"]
        require(((local or saved > 0) if case == "irregular" else saved == 0)
                and a["received_bytes"]-b["received_bytes"] == saved, "unexplained traffic")
        require(a["halo_bytes"] == b["halo_bytes"] and a["max_rows"] == b["max_rows"], "halo")
    return {k: v[2] for k, v in results.items()}


def main():
    proofs = sys.argv[1] == "--owner-proofs"
    local = sys.argv[1] == "--local-lloyd"
    order = LOCAL_ORDER if local else PROOF_ORDER if proofs else ORDER
    case, *parents = sys.argv[2 if proofs or local else 1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = min(2, ranks)
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"lloyd-{job}"
    out.mkdir()
    report = dict(job=job, case=case, side=side, source=(base/"revision").read_text().strip(),
                  binary=sha(base/"driver"), toolchain=(base/"toolchain").read_text().splitlines(),
                  runner=sha(Path(__file__)), affinity=sha(base/"affinity.py"), runs={})
    require(report["source"] == (LOCAL_SOURCE if local else PROOF_SOURCE if proofs else SOURCE), "unexpected solver")

    def reference(key, tag):
        path = Path(parents.pop(0)).resolve()
        proof = json.loads((path/"run.json").read_bytes())
        require(all(proof[k] == report[k] for k in ("side", "binary", "source", "runner",
                "affinity", "toolchain")) and proof["case"] == key and
                proof["runs"][tag]["checkpoint"] == sha(path/tag), "reference mismatch")
        report[tag] = proof["job"]
        return path/tag, measure(key, tag, proof["runs"][tag], owner_proofs=proofs, local=local)[0]

    seed = "new"
    if not serial:
        image, expected = reference(f"s{side}" if side != 4 else "gas", "serial")
        if case == "prefix":
            expected = expected[0][:2], []
        elif case == "restart":
            prefix, history = reference("prefix", "prefix")
            require(history == (expected[0][:2], []), "restart prefix")
            seed, expected = str(prefix), (expected[0][2:], [])
    require(not parents, "unexpected input")

    hosts = {}
    results = {}
    for tag in order[case]:
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers)]
        if side != 4:
            args.append("--scaling")
        if not serial:
            args.extend(["--potential", "--sync-rows"])
            if tag != "sync":
                args.append("--compact-lloyd")
            if local or (proofs and tag != "compact"):
                args.append("--owner-proofs")
            if local and tag != "owners":
                args.append("--local-lloyd")
        args += ["wave" if side != 4 else "irregular", "switch" if side != 4 else "mixed", seed,
                 "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        start = time.monotonic()
        subprocess.run(args, cwd=out, check=True, timeout=900)
        seconds = time.monotonic()-start
        part = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                    checkpoint=sha(out/tag), seconds=seconds,
                    reports=[capture(out, tag, i, hosts) for i in range(ranks)])
        results[tag] = measure(case, tag, part, owner_proofs=proofs, local=local)
        trace = results[tag][0]
        if not serial:
            require(trace == expected, "different serial trace")
            if tag != "prefix":
                require(image.read_bytes() == (out/tag).read_bytes(), "native image")
        report["runs"][tag] = part
        print(tag, seconds, part["checkpoint"], flush=True)
    print(compare(case, results, owner_proofs=proofs, local=local), flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
