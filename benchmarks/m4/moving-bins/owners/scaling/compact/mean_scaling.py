"""Paired 16³ moving-window comparisons across two Slurm nodes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from run import require, science, sha


def main():
    path = Path.cwd()
    side = int(sys.argv[1])
    motion = sys.argv[2:3] == ["--mixed-motion"]
    window = motion or sys.argv[2:3] == ["--window-inputs"]
    backup = window or sys.argv[2:3] == ["--owner-rollback"]
    gas = backup or sys.argv[2:3] == ["--split-gas"]
    args_in = sys.argv[3:] if gas else sys.argv[2:]
    if backup:
        import rollback_rows as review
    elif gas:
        import gas_rows as review
    else:
        import mean_rows as review
    job, ranks, workers = (int(os.environ["SLURM_"+key]) for key in
                           ("JOB_ID", "NTASKS", "CPUS_PER_TASK"))
    serial = ranks == 1
    nodes = 1 if serial else 2
    require(side == 16 and int(os.environ["SLURM_JOB_NUM_NODES"]) == nodes
            and (workers == 1 if serial else (ranks, workers) in ((4, 2), (8, 1))), "wrong Slurm layout")
    out = path/f"mean-{job}"
    out.mkdir()
    report = dict(job=job, side=side, source=(path/"revision").read_text().strip(),
                  binary=sha(path/"driver"), runner=sha(Path(__file__)), affinity=sha(path/"affinity.py"),
                  toolchain=(path/"toolchain").read_text().splitlines(), runs={})
    if gas:
        report["gas_witness"] = sha(path/"gas_rows.py")
    if backup:
        report["backup_witness"] = sha(path/"rollback_rows.py")
    if window:
        import compare_checkpoints
        if motion:
            import motion_rows
            report["motion_witness"] = sha(path/"motion_rows.py")
        report["before"] = sha(path/"before")
        report["before_source"] = (path/"before_revision").read_text().strip()
        report["comparator"] = sha(path/"compare_checkpoints.py")
        require(report["before"] != report["binary"] and report["source"] != report["before_source"],
                "two distinct solver builds required")
    baselines = ["control0", "trial0"] if window else ["serial"]
    require(len(args_in) == (0 if serial else 1), "reference argument")
    if not serial:
        ref = Path(args_in[0]).resolve()
        proof = json.loads((ref/"run.json").read_bytes())
        require(list(proof["runs"]) == baselines and all(proof[k] == report[k] for k in
                ("side", "source", "binary", "affinity", "runner", "toolchain")), "wrong reference")
        report["reference"] = proof["job"]
        require(proof.get("gas_witness") == report.get("gas_witness"), "different gas route")
        require(proof.get("backup_witness") == report.get("backup_witness"), "different rollback route")
        if window:
            require(all(proof[k] == report[k] for k in ("before", "before_source", "comparator")),
                    "window reference changed")
        references = {}
        require(proof.get("motion_witness") == report.get("motion_witness"), "different motion route")
        for tag in baselines:
            history = science(ref, tag, 0, side)
            require(proof["runs"][tag]["checkpoint"] == history[0][-1][-1] == sha(ref/tag),
                    "changed serial checkpoint")
            references[tag] = history
    report["witness"] = sha(path/"mean_rows.py")
    report["reference_code"] = sha(path/"run.py")
    order = baselines.copy() if serial else []
    if not serial:
        require(all(report[k] == proof[k] for k in ("witness", "reference_code")), "checker changed")
        for index in range(3):
            pair = [f"control{index}", f"trial{index}"]
            order.extend(pair if (index+ranks.bit_length()) % 2 else reversed(pair))
    hosts = {}
    placement = None
    for tag in order:
        mode = tag.rstrip("012")
        original = window and mode == "control"
        if window:
            # Both builds use the identical owner rollback path.
            mode = "serial" if serial else "trial"
        policy = "forced" if serial else "assembly"
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(path/"affinity.py"), str(path/("before" if original else "driver")),
                "serial" if serial else str(workers), "--scaling"]
        if not serial:
            args.extend(["--peers", "--sync-rows", "--compact-lloyd", "--owner-proofs",
                         "--local-lloyd", "--local-sweeps", "--incident-supports",
                         "--owner-columns", "--owner-lloyd"])
            if mode == "trial" or gas:
                args.append("--split-mean")
            if backup or (mode == "trial" and gas):
                args.append("--split-gas")
            if backup and mode == "trial":
                args.append("--owner-rollback")
        args += ["wave", "switch", "new", "end", tag, policy]
        args.append("16")
        start = time.monotonic()
        subprocess.run(args, check=True, timeout=600, cwd=out)
        seconds = time.monotonic()-start
        checkpoint = sha(out/tag)
        if serial:
            expected = science(out, tag, 0, side)
        else:
            baseline = baselines[0] if original else baselines[-1]
            expected = references[baseline]
            require((out/tag).read_bytes() == (ref/baseline).read_bytes(), "native file differs")
        require(checkpoint == expected[0][-1][-1], "on-disk digest differs")
        pins = set()
        records = []
        for rank in range(ranks):
            require(science(out, tag, rank, side) == expected, f"serial mismatch on rank {rank}")
            lines = (out/f"{tag}-{rank}.log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = {(binding["node"], cpu) for cpu in binding["cpus"]}
            require(len(mask) == workers and not pins & mask, "overlapping rank affinity")
            pins.update(mask)
            keep = ("DIVB ", "COST ", "MEAN ", "FIELD ", "GAS ", "PREDICTED ", "PHASE ")
            if motion:
                keep += ("SCALAR ", "SWEEPS ", "SUPPORTS ", "SYNCROWS ")
            if gas:
                keep += ("FOLD ",)
            if backup:
                keep += ("BACKUP ", "RESTORED ", "WRITE ")
            records.append(dict(node=hosts.setdefault(binding["node"], len(hosts)),
                                cpus=binding["cpus"], diagnostics=[v for v in lines if v.startswith(keep)],
                                trace=(out/f"{tag}-{rank}.txt").read_text().splitlines()))
            phases = [line.split() for line in lines if line.startswith("PHASE ")]
            require(len(phases) == (0 if serial else 16) and all(int(row[3]) == workers
                    for row in phases), "inactive or incomplete team")
        require(len({node for node, cpu in pins}) == nodes, "node count")
        current = [(r["node"], r["cpus"]) for r in records]
        if placement is None:
            placement = current
        require(current == placement, "paired rank placement changed")
        case = dict(side=side, ranks=ranks, workers=workers, mode=mode)
        doc = dict(case=case, ranks=records, seconds=seconds, checkpoint=checkpoint)
        if not serial:
            doc["rows"] = review.census(doc)
            doc["received"] = sum(int(s.split()[-1]) for r in records
                                  for s in r["diagnostics"] if s.startswith("COST "))
        report["runs"][tag] = doc
        if window and len(report["runs"]) % 2 == 0:
            control, trial = ["control"+tag[-1], "trial"+tag[-1]]
            left, right = report["runs"][control], report["runs"][trial]
            if motion:
                left = motion_rows.equivalent(left, False)
                right = motion_rows.equivalent(right, True)
            compare_checkpoints.histories(left, right)
            count = compare_checkpoints.compare(
                (out/control).read_bytes(), (out/trial).read_bytes(), report["before"], report["binary"])
            report.setdefault("matched_bytes", []).append(count)
        elif not serial and len(report["runs"]) % 2 == 0:
            control, trial = [report["runs"][name+tag[-1]] for name in ("control", "trial")]
            review.compare(control["rows"], trial["rows"], ranks, control["received"], trial["received"])
        print(tag, side, ranks, workers, seconds, checkpoint, flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    main()
