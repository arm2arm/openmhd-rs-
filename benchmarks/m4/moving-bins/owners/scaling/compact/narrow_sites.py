"""Audit narrow periodic halo trials against the paired clipping archive."""
from pathlib import Path
import json
import re
import sys

from paired_sites import FIELDS, MOVING, integers, require, sha, verify as paired

SOURCE = "1cc71d40db39e9cb62ba9185b68a5b947fbca35f"
HERE = Path(__file__).resolve().parent
REFERENCE = (HERE / "../../../../../../tests/reference/m3_paired_sites" / MOVING[:10]).resolve()
PINS = {"REANA": "4929c4450321f686b8e7df9cefaadf92a051b6b878728994b4224ef349bd52b7",
        "Slurm": "42e2479b3943c5ac35c4567fe4ecaad0dfce5aa80d1dfe86280fb3e1e6e8493b"}
SHARED = ((8, 1, 1), (8, 2, 1), (8, 4, 1), (8, 4, 2), (8, 8, 1), (16, 8, 1))
REANA = {"static": SHARED + ((2, 1, 1), (4, 2, 1), (32, 4, 2), (32, 8, 1)),
         "moving": SHARED + ((4, 4, 2),), "retry": ((8, 2, 1), (8, 4, 1))}
SLURM = {"static": ((8, 4, 2), (16, 8, 1)), "moving": ((8, 4, 2), (16, 8, 1)),
         "retry": ((8, 4, 1),)}


def previous(platform, path=None):
    path = path or REFERENCE / (platform.lower()+".json")
    require(sha(path) == PINS[platform], "paired archive")
    return {(r["mode"], *r["shape"]): r for r in json.loads(path.read_bytes())}


def read_tags(lines, rank, moving):
    stages = ("start", "end") if moving else ("start",)
    tags = [s.split() for s in lines if s.startswith("NARROW ")]
    result = {}
    for stage, tag in zip(stages, tags, strict=True):
        require(len(tag) == 6 and tag[:3] == ["NARROW", stage, str(rank)], "tag identity")
        stored, retry, received = map(int, tag[3:])
        integers((stored, retry, received))
        require(retry in (0, 1), "retry decision")
        result[stage] = (stored, retry, received)
    return result, [s for s in lines if not s.startswith("NARROW ")]


def verify(record, prior):
    mode, shape = record["mode"], record["shape"]
    side, p, w = shape
    n = side**3
    moving = mode == "moving"
    fallback = mode == "retry"
    require(record["source"] == SOURCE and len(record["ranks"]) == p, "rank or source")
    if not fallback:
        original = prior[(mode, *shape)]
        controls, reference = paired(original)
    measured = []
    recovered = []
    for i, data in enumerate(record["ranks"]):
        tags, lines = read_tags(data, i, moving)
        stored, retried, received = tags["start"]
        require(retried == int(fallback), "unexpected first decision")
        prefix = ["PATCH" if moving else "CLIPS", "retry" if fallback else "irregular",
                  str(side), str(w), str(i)]
        values = lines[-1].split()
        require(values[:5] == prefix, "case or rank")
        if moving:
            end, retry_end, traffic_end = tags["end"]
            before = original["ranks"][i]
            require(len(lines) == 6 and lines[1] == before[1] and lines[3:5] == before[3:5],
                    "velocity or ledger changed")
            for label, slot, sites in (("start",0,stored), ("end",2,end)):
                row, prior_row = lines[slot].split(), before[slot].split()
                require(row[:3] == prior_row[:3] and row[4:] == prior_row[4:]
                        and int(row[3]) == sites <= int(prior_row[3])
                        and controls[i]["cells"]+int(row[4]) <= sites, label+" imports")
            old = before[-1].split()
            require(len(values) == len(old) and values[:-4] == old[:-4]
                    and values[-3] == old[-3] and int(values[-4]) == received
                    and min(map(int, values[-2:])) > 0, "patch")
            require(not retry_end and bool(traffic_end) == (p > 1), "endpoint decision")
        else:
            require(len(lines) == 1, "clip count")
            row = dict(zip(FIELDS, map(int, values[5:]), strict=True))
            integers(row.values())
            require((stored, received) == (row["resident"], row["received"])
                    and min(row["ns"], row["control_ns"]) > 0, "clip metrics")
            if fallback:
                recovered.append(row)
                require(row["cells"] == (1 if i == 0 else n-1 if i == 1 else 0)
                        and stored == (n if i < 2 else 0)
                        and bool(row["faces"]) == (i < 2)
                        and row["supports"] >= 9*row["faces"]
                        and received > row["control"], "fallback inventory")
            else:
                require(all(row[k] == controls[i][k] for k in FIELDS
                            if k not in ("ns", "control_ns", "resident", "received")),
                        "changed clip inventory")
        if not fallback:
            control = controls[i]
            require(control["cells"]+control["imported"] <= stored <= control["resident"],
                    "resident count")
            remote = stored-control["cells"]
            # The initial jittered grid takes one directory round. Each
            # 512-row tile adds one 26-byte framed vote per remote rank.
            fixed = 193*(p-1)+4*(n-control["cells"])+56*remote+26*(p-1)*((n+511)//512)
            peers, rest = divmod(received-control["control"]-fixed, 120)
            require(not rest and int(remote > 0) <= peers <= min(remote,p-1), "vote framing")
        measured.append(tags)
    result = dict(peak=max(t["start"][0] for t in measured),
                  received=sum(t["start"][2] for t in measured), retried=fallback)
    if fallback:
        a, b, *idle = recovered
        require(a["total"] == b["faces"] and a["faces"] == a["imported"] > 0
                and b["imported"] == 1 and all(r["total"] == b["total"] for r in recovered)
                and all(r["imported"] == r["supports"] == 0 for r in idle),
                "uneven clip coverage")
        result.update(faces=b["total"], contacts=sum(r["supports"] for r in recovered))
    else:
        result.update(wide_sites=reference["sites"], wide_received=reference["received"],
                      faces=reference["faces"], contacts=reference["contacts"])
    if moving:
        result.update(end=max(t["end"][0] for t in measured),
                      end_bytes=sum(t["end"][2] for t in measured), wide_end=reference["end"])
    return result


def summarize(records, platform, baseline=None):
    require(platform in PINS, "platform")
    expected = REANA if platform == "REANA" else SLURM
    prior = previous(platform, baseline)
    matrix, builds, jobs, layouts, starts = {}, {}, set(), {}, {}
    for record in records:
        mode = record["mode"]
        shape = tuple(record["shape"])
        integers(shape)
        require(mode in expected and shape in expected[mode], "layout")
        side, p, w = shape
        key = f"{mode} {side} {p} {w}"
        job = record["job"]
        require(key not in matrix and job not in jobs, "duplicate case or job")
        jobs.add(job)
        build = (record["binary"], record["runner"])
        require(all(re.fullmatch("[0-9a-f]{64}", s) for s in build)
                and builds.setdefault(mode == "moving", build) == build, "build provenance")
        if platform == "Slurm":
            binding = record["binding"]
            require(type(job) is int and job > 0 and len(binding) == p
                    and all(r[0] == 2*i//p and len(r[1]) == w for i, r in enumerate(binding))
                    and len({(host, c) for host, cpus in binding for c in cpus}) == p*w, "binding")
            for _, cpus in binding:
                integers(cpus)
        else:
            require(all(re.fullmatch("[0-9a-f]{64}", s) for s in (job, record["receipt"])),
                    "workflow identity")
        result = verify(record, prior)
        prefix = ("retry" if mode == "retry" else "irregular", side, p)
        initial = [r[0] for r in record["ranks"]]
        require(starts.setdefault(prefix, initial) == initial, "initial rank disagreement")
        require(layouts.setdefault((mode, side, p), result) == result, "worker dependence")
        matrix[key] = result
    require(len(matrix) == sum(map(len, expected.values())), "incomplete comparison")
    return matrix


def slurm(folder, mode, side, ranks, workers, job):
    rows, binding, nodes = [], [], {}
    for rank in range(ranks):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        binding.append([nodes.setdefault(info["node"], len(nodes)), info["cpus"]])
        lines = stem.with_suffix(".txt").read_text().splitlines()
        rows.append([v for v in lines if v.startswith(("NARROW ", "CLIPS ", "RESIDENT ",
                                                     "RATES ", "SWEEP ", "PATCH "))])
    record = dict(mode=mode, shape=[side, ranks, workers], job=job, binding=binding,
                  binary=sha(Path("driver" if mode == "moving" else "clip")),
                  runner=sha(Path("narrow_sites.sh")), source=Path("revision").read_text().strip(),
                  ranks=rows)
    require((side, ranks, workers) in SLURM[mode], "unregistered case")
    print(verify(record, previous("Slurm", Path("slurm-paired.json"))))
    (folder/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")


if __name__ == "__main__":
    slurm(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
