"""Compare incident and shared sweeps on the same cores, including a 2-to-4 restart."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from compact_run import CASES, capture as basic, measure, require, sha
from review_compact import resumed

SOURCE = "5eab34d728b72641e19dcdc281216a27bcf7d9e6"
SUPPORT_SOURCE = "b67b59d9ca78d0e652088079f446a4f02f618a81"
MOMENT_SOURCE = "6849bed3884c55826eec441c683dd15043e58b6a"
COLUMN_SOURCE = "086abcb011bb057d9429e8edc63f80186d03a087"
LLOYD_SOURCE = "9a033e0c8d5b0440c229c282891ec1686e75a701"
REVISIONS = (SOURCE, SUPPORT_SOURCE, MOMENT_SOURCE, COLUMN_SOURCE, LLOYD_SOURCE)
ORDER = {"gas": ["serial"], "s8": ["serial"], "prefix": ["prefix"], "restart": ["restart"],
         "irregular": ["shared", "incident"], "small": ["incident", "shared"]}


def capture(folder, tag, rank, nodes):
    report = basic(folder, tag, rank, nodes)
    lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
    report["diagnostics"].extend(v for v in lines if v.startswith(("SWEEPS ", "SUPPORTS ", "MOMENTS ", "COLUMNS ", "PREDICTED ")))
    return report


def check_supports(tag, part, inventory, ticks, item):
    """Cross-check retained polygon counts with independently routed sweep faces."""
    enabled = tag not in ("serial", "shared")
    totals = []
    for rank, record in enumerate(part["reports"]):
        rows = [s.split() for s in record["diagnostics"] if s.startswith("SUPPORTS ")]
        require(len(rows) == (len(ticks) if enabled else 0), "support clock")
        count = [0]*5
        for t, row in enumerate(rows, 1):
            require(len(row) == 10 and row[:3] == ["SUPPORTS", str(rank), str(t)], "support step")
            cut, faces, vertices, planes, rates, here, full = map(int, row[3:])
            require((here, full) == inventory[rank][t-1][:3:2], "support routing")
            require(cut == int(ticks[t-1][1] != ticks[t-1][2]), "support close")
            require(faces == rates == (here if cut else full), "support coverage")
            require(vertices >= 3*faces and planes >= 3*vertices, "support inventory")
            if full in (3*8**3, 3*16**3):
                require(vertices == 4*faces and planes == 7*vertices, "product vertex contacts")
            for j, value in enumerate((cut, faces, vertices, planes, rates)):
                count[j] += value
        totals.append(count)
    if enabled:
        item["mixed_ticks"] = totals[0][0]
        for j, field in enumerate(("support_faces", "vertices", "planes", "polygon_rates"), 1):
            item[field] = [row[j] for row in totals]
        require(max(item["polygon_rates"]) < item["swept"], "no reduction in derivative storage")


def check(case, tag, part, supports=False, *, order=None):
    require(tag in (ORDER[case] if order is None else order), "wrong variant")
    # Both MPI variants use the exact same cuts, prediction and owner proofs.
    name = "local" if tag in ("shared", "incident") else tag
    trace, cuts, item = measure(case, name, part, local=True)
    enabled = tag != "serial" and (supports or tag != "shared")
    ticks = len(trace[0])
    inventory = []
    for rank, record in enumerate(part["reports"]):
        rows = [line.split() for line in record["diagnostics"] if line.startswith("SWEEPS ")]
        require(len(rows) == (ticks if enabled else 0), "sweep clock")
        values = []
        for t, row in enumerate(rows, 1):
            require(len(row) == 7 and row[:3] == ["SWEEPS", str(rank), str(t)], "sweep step")
            here, produced, full, ns = map(int, row[3:])
            require(0 < produced <= here <= full and ns > 0, "sweep rank census")
            values.append((here, produced, full, ns))
        inventory.append(values)
    if enabled:
        totals = []
        for i, step in enumerate(zip(*inventory, strict=True)):
            full = step[0][2]
            require(all(r[2] == full for r in step) and sum(r[1] for r in step) == full,
                    "sweep producer coverage")
            require(full < sum(r[0] for r in step) <= 2*full, "sweep multiplicity")
            # At the common close every face must have committed.
            row = trace[0][i]
            require(int(row[4]) <= full and (row[1] != row[2] or int(row[4]) == full),
                    "sweep close count")
            totals.append(full)
        item["swept"] = sum(totals)
        item["retained"] = [sum(x[0] for x in rank) for rank in inventory]
        item["sweep_ns"] = max(sum(x[3] for x in rank) for rank in inventory)
        require(max(item["retained"]) < item["swept"], "no reduction in sweep storage")
    if supports:
        check_supports(tag, part, inventory, trace[0], item)
    if case == "restart":
        item["pending"] = resumed(part)
        require(item["pending"] == 32, "wrong pending count")
    return trace, cuts, item


def compare(case, results, *, order=None):
    require(list(results) == (ORDER[case] if order is None else order), "wrong launch order")
    if len(results) == 2:
        (x, a, old), (y, b, new) = [results[t] for t in ("shared", "incident")]
        require(x == y, "different sweep trajectory")
        if "swept" in old:
            require(old["retained"] == new["retained"] and old["swept"] == new["swept"],
                    "different sweep ownership")
        # Extra communications change the row count, not the cut or fits.
        require(a[1:] == b[1:] and [row[:-1] for row in a[0]] == [row[:-1] for row in b[0]],
                "different placement, drift or predictor")
        for field in ("global_faces", "path_checks", "path_bytes", "prediction_bytes",
                      "halo_bytes", "resident_cells", "incident_faces", "peer_bytes"):
            require(old[field] == new[field], "changed " + field)
        if "owner_rebuilds" in new:
            for field in ("support_faces", "moment_faces", "sent_entries", "received_entries",
                          "column_bytes", "imported"):
                require(old[field] == new[field], "changed " + field)
            require(new["received_bytes"]-old["received_bytes"] ==
                    new["site_bytes"]+new["velocity_bytes"], "unexplained prediction traffic")
        elif "column_bytes" in new:
            require(old["support_faces"] == new["support_faces"], "different incident faces")
            require(max(old["transpose_only"]) > 0, "missing transpose control")
            ranks = len(new["column_bytes"])
            # COST counts direct payloads and their all-to-all size words.
            cost = sum(new["column_bytes"]) + 8*ranks*(ranks-1)*new["mixed_ticks"]
            require(new["received_bytes"]-old["received_bytes"] == cost,
                    "unexplained column traffic")
    return {tag: r[2] for tag, r in results.items()}


def check_moments(tag, part, item, source):
    """Match the direct and transpose-only surface moments to each validated route."""
    enabled = source in (MOMENT_SOURCE, COLUMN_SOURCE) and tag not in ("serial", "shared")
    totals, remote = [], []
    for rank, record in enumerate(part["reports"]):
        rows = [s.split() for s in record["diagnostics"] if s.startswith("MOMENTS ")]
        supports = [s.split() for s in record["diagnostics"] if s.startswith("SUPPORTS ")]
        require(len(rows) == (len(supports) if enabled else 0), "moment clock")
        count = halo = 0
        for t, row in enumerate(rows, 1):
            require(len(row) == 7 and row[:3] == ["MOMENTS", str(rank), str(t)], "moment step")
            direct, extra, stored, full = map(int, row[3:])
            route = supports[t-1]
            require((direct, full) == (int(route[4]), int(route[9])), "moment route")
            require(extra >= 0 and direct + extra == stored <= full, "moment inventory")
            count += stored
            halo += extra
        totals.append(count)
        remote.append(halo)
    if enabled:
        item["moment_faces"] = totals
        item["transpose_only"] = remote


def check_columns(tag, part, item, source):
    """Match the mixed ticks, directed packets and global transpose census."""
    enabled = source == COLUMN_SOURCE and tag not in ("serial", "shared")
    ranks = part["ranks"]
    history = []
    for rank, record in enumerate(part["reports"]):
        rows = [s.split() for s in record["diagnostics"] if s.startswith("COLUMNS ")]
        supports = [s.split() for s in record["diagnostics"] if s.startswith("SUPPORTS ")]
        require(len(rows) == (len(supports) if enabled else 0), "column clock")
        samples = []
        for t, row in enumerate(rows, 1):
            require(len(row) == 6 and row[:3] == ["COLUMNS", str(rank), str(t)], "column step")
            sent, received, size = map(int, row[3:])
            require(min(sent, received, size) >= 0, "negative column count")
            if int(supports[t-1][3]):
                # Two cell indices and three doubles, plus a sealed header per sender.
                peers, excess = divmod(size-40*received, 136)
                require(not excess and int(received > 0) <= peers <= min(received, ranks-1),
                        "column framing")
            else:
                require(sent == received == size == 0, "column exchange at common close")
            samples.append((sent, received, size))
        history.append(samples)
    if enabled:
        require(item["moment_faces"] == item["support_faces"] and not any(item["transpose_only"]),
                "retained foreign moment")
        for tick in zip(*history, strict=True):
            require(sum(r[0] for r in tick) == sum(r[1] for r in tick), "column imbalance")
        require(sum(any(r[1] for r in tick) for tick in zip(*history)) == item["mixed_ticks"],
                "missing column exchange")
        for j, field in enumerate(("sent_entries", "received_entries", "column_bytes")):
            item[field] = [sum(r[j] for r in rank) for rank in history]


def check_owner_lloyd(case, tag, part, item):
    """Cover both local rebuilds, their votes and one final velocity publication."""
    enabled = tag not in ("serial", "shared")
    ranks = part["ranks"]
    side = CASES[case][0]
    ticks = {"prefix": 2, "restart": 14}.get(case, 16)
    offset = 2 if tag == "restart" else 0
    opens = sum((i+offset) % 4 == 0 for i in range(ticks)) if side == 4 else 0
    for rank, record in enumerate(part["reports"]):
        rows = [s.split() for s in record["diagnostics"] if s.startswith("PREDICTED ")]
        require(len(rows) == (ticks if enabled else 0), "prediction clock")
        for i, row in enumerate(rows):
            active = side == 4 and (i+offset) % 4 == 0
            require(row[:3] == ["PREDICTED", str(rank), str(i+1)]
                    and list(map(int, row[3:])) == ([2, 64, 0] if active else [0, 0, 0]),
                    "owner Lloyd census")
    if enabled:
        # The 4^3 gas cloud needs all sites in the restricted halo. The
        # plane wave follows the unchanged analytic path. Totals below count
        # framed application receipts in addition to the prior clip ledgers.
        directory = 2*opens*(ranks-1)*(ranks*(193+120+26)+60*64)
        velocities = opens*(ranks-1)*(8*ranks+73*64)
        item.update(owner_rebuilds=2*opens, trial_sites=64 if opens else 0,
                    site_bytes=directory, velocity_bytes=velocities)


def check_run(case, tag, part, source):
    # For the column study both paths retain only incident polygon data.
    mode = "incident" if source in (COLUMN_SOURCE, LLOYD_SOURCE) and tag == "shared" else tag
    result = check(case, mode, part, source != SOURCE)
    if source == LLOYD_SOURCE:
        check_moments(mode, part, result[2], COLUMN_SOURCE)
        check_columns(mode, part, result[2], COLUMN_SOURCE)
        check_owner_lloyd(case, tag, part, result[2])
    else:
        check_moments(mode, part, result[2], source)
        check_columns(tag, part, result[2], source)
    return result


def summarize(jobs, runner, source=SOURCE):
    require(source in REVISIONS, "unknown study")
    require(set(jobs) == set(ORDER) and len({j["job"] for j in jobs.values()}) == len(ORDER),
            "job coverage")
    common = jobs["gas"]
    require(all(re.fullmatch("[0-9a-f]{64}", common[key]) for key in ("binary", "affinity", "runner")),
            "build hashes")
    serial, result = {}, {}
    for case in ORDER:
        report = jobs[case]
        side, ranks, _ = CASES[case]
        require(report["source"] == source and report["case"] == case and report["side"] == side
                and report["runner"] == runner and all(report[k] == common[k] for k in
                ("toolchain", "binary", "affinity")), "source, runner or executable")
        if ranks > 1:
            require(report["serial"] == jobs["gas" if side == 4 else "s8"]["job"], "serial parent")
        if case == "restart":
            require(report["prefix"] == jobs["prefix"]["job"], "restart parent")
        results = {}
        for tag, part in report["runs"].items():
            results[tag] = check_run(case, tag, part, source)
            trace = results[tag][0]
            if ranks == 1:
                serial[side] = trace
            else:
                expected = serial[side]
                if case == "prefix":
                    expected = expected[0][:2], []
                elif case == "restart":
                    expected = expected[0][2:], []
                require(trace == expected, "different serial trace")
        result[case] = compare(case, results)
    return result


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = min(2, ranks)
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"dyadic-{job}"
    out.mkdir()
    report = dict(job=job, case=case, side=side, source=(base/"revision").read_text().strip(),
                  binary=sha(base/"driver"), toolchain=(base/"toolchain").read_text().splitlines(),
                  runner=sha(Path(__file__)), affinity=sha(base/"affinity.py"), runs={})
    source = report["source"]
    require(source in REVISIONS, "unexpected solver")
    supports = source != SOURCE

    def reference(key, tag):
        path = Path(parents.pop(0)).resolve()
        proof = json.loads((path/"run.json").read_bytes())
        require(all(proof[k] == report[k] for k in ("side", "binary", "source", "runner",
                "affinity", "toolchain")) and proof["case"] == key and
                proof["runs"][tag]["checkpoint"] == sha(path/tag), "reference mismatch")
        report[tag] = proof["job"]
        return path/tag, check_run(key, tag, proof["runs"][tag], source)[0]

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
    for tag in ORDER[case]:
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers)]
        if side != 4:
            args.append("--scaling")
        if not serial:
            args.extend(["--peers", "--sync-rows", "--compact-lloyd", "--owner-proofs", "--local-lloyd"])
            if supports or tag != "shared":
                args.append("--local-sweeps")
            if supports and (tag != "shared" or source in (COLUMN_SOURCE, LLOYD_SOURCE)):
                args.append("--incident-supports")
            if source == LLOYD_SOURCE or (source == COLUMN_SOURCE and tag != "shared"):
                args.append("--owner-columns")
            if source == LLOYD_SOURCE and tag != "shared":
                args.append("--owner-lloyd")
        args += ["wave" if side != 4 else "irregular", "switch" if side != 4 else "mixed", seed,
                 "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        start = time.monotonic()
        subprocess.run(args, cwd=out, check=True, timeout=900)
        seconds = time.monotonic()-start
        part = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                    checkpoint=sha(out/tag), seconds=seconds,
                    reports=[capture(out, tag, i, hosts) for i in range(ranks)])
        results[tag] = check_run(case, tag, part, source)
        trace = results[tag][0]
        if not serial:
            require(trace == expected, "different serial trace")
            if tag != "prefix":
                require(image.read_bytes() == (out/tag).read_bytes(), "native image")
        report["runs"][tag] = part
        print(tag, seconds, part["checkpoint"], flush=True)
    print(compare(case, results), flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
