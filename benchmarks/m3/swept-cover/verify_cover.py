"""Audit swept-cover counts and native MPI agreement against the prior build."""
import gzip
import json
from statistics import median
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"owner-slopes"))
import verify_slopes as slopes
from allocation import require, sha

replay = slopes.replay
SOURCE = "f01c45d557db11c39c3a166859cabc05b67c3e47"
DATA = replay.ROOT/"tests/reference/m3_swept_cover"/SOURCE[:10]
ARCHIVE = "88c53af0b8a5e813188248be873543a076b3cbd0ec3c552006bcd13a143750b0"
PAIRS = "2bc206360b94065b421813e35faf3e9a65715add48cb54608fd738a8160a2852"


def inventory(rows, side, prefix, tight):
    n = side**3
    steps = 2 if prefix else 14
    openings = [1] if prefix else [3, 7, 11]
    checks = [0]*steps
    broad = kept = 0
    metadata = []
    proof = []
    for rank, record in enumerate(rows):
        def series(tag, present=True):
            table = [s.split() for s in record["diagnostics"] if s.startswith(tag+" ")]
            require([(int(s[1]), int(s[2])) for s in table] ==
                    ([(rank,i+1) for i in range(steps)] if present else []), tag+" coverage")
            return [r[3:] for r in table]

        windows = series("WINDOW")
        cuts = series("PATHSITES", tight)
        metadata.append([r[:6] for r in windows])
        times = [float(r[-1]) for r in windows]
        require(all(len(r) == 9 for r in windows) and
                all(math.isfinite(t) and t >= 0 for t in times), "path times")
        proof.append(sum(times))
        for i, row in enumerate(windows):
            owners = int(row[1])
            require(0 <= owners <= n and int(row[4]) == (n if i+1 in openings else 0),
                    "proof population")
            checks[i] += owners
            if tight:
                local, before, after = map(int, cuts[i])
                require(local == owners and local <= after <= before <= n*local,
                        "swept site counts")
                broad += before
                kept += after
    require(checks == [n if i+1 in openings else 0 for i in range(steps)], "path owners")
    return metadata, sum(checks), broad, kept, max(proof)


def compare(doc, native):
    cases = doc["cases"]
    keys = {k for k,*_ in slopes.configurations()}
    require(set(cases) == set(doc["workflows"]) == keys and set(native) == keys-{"fault4"},
            "registered layouts")
    require(len(set(doc["workflows"].values())) == len(keys), "unique allocation")
    prior = slopes.DATA/"mpich.zip"
    require(sha(prior.read_bytes()) == slopes.ARCHIVE, "previous archive")
    previous, images = replay.load(prior, "reana.json")
    driver = sha((HERE/"case.py").read_bytes())
    for name, mode, n, ranks, workers in slopes.configurations():
        item = cases[name]
        spec = item["case"]
        require((spec["side"], spec["mode"], spec["ranks"], spec["workers"]) ==
                (n,mode,ranks,workers) and not spec["wave"], "case layout")
        require(spec["source"] == SOURCE and spec["runner"] == driver, "input build")
        if mode == "fault":
            require(spec["binary"] == doc["fault"] and
                    item["faults"] == previous["cases"]["fault4"]["faults"], "rollback")
            continue
        require(spec["binary"] == doc["binary"] and len(item["ranks"]) == ranks, "solver")
        require(sha(native[name]) == item["checkpoint"], "stored bytes")
    result = []
    for n in (4,8):
        prefix, serial = f"prefix{n}", f"serial{n}"
        ref = replay.check_files(native, cases, doc["binary"], n, prefix)
        replay.history(cases[serial]["ranks"], ref, 0)
        replay.history(cases[prefix]["ranks"], ref[:2], 0)
        old = replay.serial_rows(previous["cases"][serial], n)
        require([v[:-1] for v in ref] == [v[:-1] for v in old], "physical baseline")
        for key in (prefix, serial):
            replay.compare(images[key], native[key], previous["binary"], doc["binary"])
        rows = cases[prefix]["ranks"]
        slopes.inventory(rows, n, True, 0, 2)
        inventory(rows, n, True, True)
        for r in ((4,8) if n == 8 else (4,)):
            pairs = []
            key = str(n)+("r8" if r==8 else "")
            for mode in ("control", "restart"):
                name = mode+key
                case = cases[name]
                rows = case["ranks"]
                require(case["case"]["parent"] == ref[1][-1], "pending input")
                require(native[name] == native[serial], "serial byte comparison")
                replay.history(rows, ref[2:], 2)
                magnetic = slopes.inventory(rows, n, True, 2, 14)
                routes, checks, before, after, proof = inventory(rows, n, False, mode=="restart")
                cost = slopes.costs(rows, n, native[prefix])
                pairs.append((magnetic, routes, checks, cost["traffic"], proof, cost["advance"]))
            control, tight = pairs
            require(control[:4] == tight[:4], "magnetic work or routing changed")
            require(before >= after and (n==4 or before > after), "no reduction")
            result.append((n,r,checks,before,after,control[4:],tight[4:]))
    return result


def verify():
    path = DATA/"mpich.zip"
    require(sha(path.read_bytes()) == ARCHIVE, "archive digest")
    return compare(*replay.load(path, "reana.json"))


def tables(result):
    yield "| Cells | MPI × workers | Proofs | Broad sites | Tight sites | Reduction | Proof (s) | Advance (s) |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for side, ranks, checks, before, after, a, b in result:
        yield (f"| {side}³ | {ranks} × {8//ranks} | {checks:,} | {before:,} | {after:,} | "
               f"{100*(1-after/before):.1f}% | {a[0]:.3f} → {b[0]:.3f} | {a[1]:.3f} → {b[1]:.3f} |")


def paired_table():
    raw = (DATA/"pairs.json.gz").read_bytes()
    require(sha(raw) == PAIRS, "paired allocation digest")
    doc, _ = replay.load(DATA/"mpich.zip", "reana.json")
    program = sha((slopes.HERE/"pair.py").read_bytes())
    rows = json.loads(gzip.decompress(raw))
    for line in slopes.timing(doc, rows, program):
        yield line.replace("Control", "Broad").replace("Owner", "Tight").replace("owner", "tight").replace("control", "broad")

    yield ""
    yield "| MPI × workers | Broad proof (s) | Tight proof (s) | Change |"
    yield "| --- | ---: | ---: | ---: |"
    for ranks in (4,8):
        clock = {"control":[], "restart":[]}
        for pair in rows:
            if pair["job"]["case"]["ranks"] != ranks:
                continue
            for side in pair["results"]:
                name = side["mode"]+("8r8" if ranks == 8 else "8")
                samples = [{"diagnostics":r} for r in side["windows"]]
                current = inventory(samples, 8, False, side["mode"]=="restart")
                baseline = inventory(doc["cases"][name]["ranks"], 8, False, side["mode"]=="restart")
                require(current[:4] == baseline[:4], "paired proof counts")
                clock[side["mode"]].append(current[-1])
        a,b = (median(clock[key]) for key in ("control","restart"))
        yield f"| {ranks} × {8//ranks} | {a:.3f} | {b:.3f} | {100*(b/a-1):+.1f}% |"


if __name__ == "__main__":
    print(*tables(verify()),sep="\n")
    if len(PAIRS) == 64:
        print(*paired_table(),sep="\n")
