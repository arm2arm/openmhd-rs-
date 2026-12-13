"""Run one shock case as a checked sequence of restartable REANA segments."""
import hashlib
import json
from pathlib import Path
import subprocess
import time

from review_initial import number, require
from stitch_segments import PhysicalReview, read_stage, read_snapshot, receipt


def args_for(case, index):
    args = ["--projected-initial-v1", case["flag"], "resume" if index else "segment",
            case["fixture"], str(case["n"]), str(case["threads"]), case["motion"],
            str(case["end"]), str(case["cap_count"]), str(case["segment_steps"])]
    if index:
        args.append(f"checkpoint-{index - 1}.bin")
    return [*args, f"checkpoint-{index}.bin"]


def verify_list(case, chain, trace):
    """Check all command identities, boundaries, hashes and native parents on replay."""
    at, prior, end = 0, "-", 0.
    with trace.open("rb") as stream:
        for i, block in enumerate(chain):
            require(block["code"] == 0 and block["args"] == args_for(case, i),
                    "matching segment command")
            marker = receipt(block["stderr"].encode())
            require(marker["first"] == at and marker["parent"] == prior
                    and end < marker["time"] <= case["end"]
                    and marker["finished"] == (i == len(chain) - 1)
                    and marker["digest"] == block["checkpoint"]
                    and marker["size"] == block["checkpoint_bytes"], "continuous checkpoint chain")
            require(0 < marker["last"] - at <= case["segment_steps"]
                    and (marker["finished"] or marker["last"] - at == case["segment_steps"]),
                    "segment length")
            at, prior, end = marker["last"], marker["digest"], marker["time"]
            start = stream.tell()
            digest = hashlib.sha256()
            last = None
            for line in stream:
                digest.update(line)
                if line.startswith(b"STAGE "):
                    last = line.split()
                if stream.tell() - start >= block["bytes"]:
                    break
            require(stream.tell() - start == block["bytes"] and digest.hexdigest() == block["stdout"]
                    and last and last[1:3] == [str(at).encode(), b"corrector"]
                    and number(last[7]) == end, "segment trace boundary and clock")
        require(chain and end == case["end"] and not stream.read(1), "complete chain")


def run(exe, env, case, trace):
    require(case["targets"] == "-" and case["segment_steps"] > 0, "positive shock segment size")
    model = dict(case, profile="projected-initial-v1", audit=False)
    physical = PhysicalReview(Path("initial.txt"), model)
    cap, clock, step, prior = case["end"] / case["cap_count"], 0., 0, "-"
    records = []
    with trace.open("xb") as combined:
        while clock < case["end"]:
            args = args_for(case, len(records))
            path = Path(f"segment-{len(records)}.txt")
            start = time.monotonic()
            with path.open("xb") as out:
                proc = subprocess.run([exe, *args], env=env, stdout=out, stderr=subprocess.PIPE)
            record = dict(args=args, code=proc.returncode, seconds=time.monotonic() - start,
                          bytes=path.stat().st_size, stderr=proc.stderr.decode())
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024**2), b""):
                    digest.update(chunk)
                    combined.write(chunk)
            combined.flush()
            record["stdout"] = digest.hexdigest()
            records.append(record)
            if proc.returncode:
                return records, proc.returncode, record["stderr"]
            marker = receipt(proc.stderr)
            checkpoint = Path(args[-1])
            record["checkpoint"] = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
            record["checkpoint_bytes"] = checkpoint.stat().st_size
            require(marker["first"] == step and marker["digest"] == record["checkpoint"]
                    and marker["size"] == record["checkpoint_bytes"] and marker["parent"] == prior,
                    "accepted segment checkpoint and parent")
            with path.open("rb") as stream:
                if step == 0:
                    header = stream.readline().split()
                    require(header[1:] == [v.encode() for v in [*args[3:7], args[8], "-"]],
                            "segment chart and resolution")
                    row = stream.readline().split()
                    require(row[0] == b"EVOLUTION" and len(row) == 16, "evolution model")
                    end, limit, *data = map(number, row[1:])
                    require((end, limit) == (case["end"], cap), "segment cap")
                    physical.header(data)
                while step < marker["last"]:
                    step += 1
                    old = read_stage(stream.readline, model, step, b"predictor", clock, cap, physical)
                    new = read_stage(stream.readline, model, step, b"corrector", clock, cap, physical)
                    require(old == new, "matching segment clocks")
                    clock = new[1]
                require(clock == marker["time"] and marker["finished"] == (clock == case["end"]),
                        "accepted native time")
                if marker["finished"]:
                    read_snapshot(stream.readline, case["n"]**3, step, clock, physical, dimensionless=True)
                require(not stream.read(1), "complete segment records")
            prior = marker["digest"]
            report = physical.result(step, partial=not marker["finished"])
            Path(f"segment-{len(records)-1}.json").write_text(json.dumps(
                dict(command=record, physical=report), allow_nan=False, indent=2) + "\n")
            print("accepted", step, clock, prior, flush=True)
    verify_list(case, records, trace)
    return records, 0, ""
