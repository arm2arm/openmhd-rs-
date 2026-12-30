"""Validate a native trajectory prefix, each intervention and every saved pair."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reciprocal"))
from compare import FULL, KIND, add_emf, agree, effects
from measure import METRICS, PIN, RULES, SCALE, TERMS, TOL, checked, numbers, parse_interval, rows
from extract import binary, stage
from frames import BANDS, WINDOWS, require


def prefix(data, count):
    lines = data.splitlines(keepends=True)
    require(len(lines) >= count and lines[count-1].endswith(b"\n"), "short prefix")
    return sha256(b"".join(lines[:count])).hexdigest()


def archive(n):
    prior = json.loads(checked(f"report{n}.json", PIN[f"local{n}"]))
    run = prior["run"] if n == 32 else prior["runs"]["local"]

    def content(name, ext):
        return lzma.decompress(checked(f"{name}{n}.xz", run["files"][f"{name}.{ext}.xz"]))

    blob = content("pairs", "bin")
    b2, err, last = binary(blob, n, "local", prior["frames"], run["checks"]["frame_hashes"])
    start = len(f"PAIRED_TUBE_1 {n}\n")
    seed = sha256(blob[start:start+8+208*2*n**3]).hexdigest()
    inputs = {"seed.sha": sha256((seed+"\n").encode()).hexdigest()}
    records, hashes = {}, []
    for name in ("stages", "flux", "recovery"):
        buf = content(name, "txt")
        count = (13*n//16+1 if name == "recovery" else 26*n//16)
        inputs["prior-"+name] = sha256(buf).hexdigest()
        records[name] = buf.decode().splitlines()
        hashes.append([name, str(count), prefix(buf, count)])
    require(records["recovery"][-1].split()[3] == last, "old endpoint")
    return dict(records=records, prefix=hashes, inputs=inputs, seed=seed, b2=b2, frame_error=err)


def windows(n, j):
    require(n in (16, 32) and j in WINDOWS, "window")
    m = n//16
    return range(j*m, (j+1)*m)


def partition(block, bins, counts, incoming, totals, rms):
    require(len(block) == 4 and [row[1] for row in block] == ["0", "1", "2", "3"]
            and [int(row[2]) for row in block] == counts, "region inventory")
    values = [[x/rms for x in numbers(r[3:], 5)] for r in block]
    require(max(abs(v[0]-m) for v, m in zip(values, incoming)) <= TOL, "incoming region")
    require(max(abs(math.fsum(v)-m) for v, m in zip(zip(*values), totals)) <= TOL,
            "region closure")
    return dict(zip(bins, values))


def profile(data, body, witness, j, incoming):
    zone = rows(body, "ZONE ")
    require(len(zone) == len(BANDS)*len(RULES), "zone rows")
    for name, result in data["rules"].items():
        fields = result["fields"]
        totals = [data["prior"]["axial"], *(fields[k]["axial"] for k in
                  ("target", "projected", "final")), result["emf"]["final"]["axial"]]
        result["groups"] = partition([v for v in zone if v[0] == name], BANDS,
                                     witness["counts"][str(j)], incoming["groups"][str(j)],
                                     totals, math.sqrt(data["initial_b2"]))


def check_snapshot(step, frame, line):
    fields = frame["fields"]
    require(frame["step"] == step and line == [str(step), frame["sha256"],
            fields["drift"]["digest"], fields["local"]["digest"]], "changed checkpoint")
    require(0 <= frame["conservation"] <= TOL, "frame budget")


def check_native(step, data, name, prior, after, j):
    local = name == "local"
    result = data["rules"][name]
    flux = prior["records"]["flux"]
    gas = prior["records"]["stages"]
    chosen = flux if local else gas
    for i, key in enumerate(("opening_flux", "predictor_flux")):
        require(chosen[2*step+i].split()[2] == result["hashes"][key], "native face flux")
    index = 2*step+1
    x, y = stage(gas[index], index, 20), stage(flux[index], index, 19)
    if local:
        keys = prior["records"]["recovery"][step+1].split()[1:4]
        require(keys == [result["hashes"]["target"], result["native"]["raw"],
                         result["native"]["final"]], "Local native fields")
    require(result["native"]["final"] == after["digest"], "native endpoint")
    for i, label in enumerate(BANDS):
        require(abs(result["groups"][label][-1]-after["groups"][str(j)][i]) <= TOL,
                "native region")
    b2 = prior["b2"]
    for measured, values in ((result["emf"]["final"], x[6:9] if local else x[:3]),
                             (result["emf"]["raw"], y[6:9] if local else x[3:6]),
                             (result["fields"]["target"], y[3:6] if local else y[:3])):
        for key, raw, scale in zip(("energy", "axial", "mean_over_scale"), values,
                                   (b2, math.sqrt(b2), SCALE)):
            require(abs(measured[key]-raw/scale) <= TOL, "archived moments")


def authenticated(job, pair, n, prior):
    text = job["progress"]
    require(f"PAIR_N={n} PAIR_RULE={pair} " in job["args"][-1]
            and rows(text, "PAIR ") == [[pair]] and "1 passed; 0 failed" in text
            and "status 0" in job["receipt"]
            and sha256(text.encode()).hexdigest() == job["output_sha256"], "job identity")
    require(all(job["inputs"][k] == v for k, v in prior["inputs"].items())
            and rows(text, "PREFIX ") == prior["prefix"], "prior prefix")
    (payload,) = [line[6:] for line in text.splitlines() if line.startswith("CHECK ")]
    witness = json.loads(payload)
    require(witness["n"] == n and witness["initial_b2"] == prior["b2"]
            and witness["frames"][0]["sha256"] == prior["seed"], "archived seed")
    keys = [0, *range(10*n//16, 13*n//16+1)]
    lines = rows(text, "FRAME ")
    require(len(lines) == len(witness["frames"]) == len(keys), "frame count")
    for k, frame, row in zip(keys, witness["frames"], lines):
        check_snapshot(k, frame, row)
    blocks = re.findall(r"^INTERVAL (\d+)\n(.*?)^END_INTERVAL$", text, flags=re.M | re.S)
    require([int(k) for k, _ in blocks] == keys[1:-1], "interval inventory")
    elapsed = {}
    kind, anchor = KIND[pair[0]], KIND[pair[1]]
    for i, (k, body) in enumerate(blocks, 1):
        step = int(k)
        j = step//(n//16)
        before = witness["frames"][i]["fields"][kind]
        after = witness["frames"][i+1]["fields"][kind]
        old = dict(before, t=step/(64*n))
        data = add_emf(parse_interval(body, n, step, prior["b2"], old, anchor), body)
        require(data["field_digest"] == before["digest"], "incoming hash")
        profile(data, body, witness, j, before)
        for side in range(2):
            idx = 2*step+side
            g = stage(prior["records"]["stages"][idx], idx, 20)
            require(data["gas"][side] == [g[12], g[13], g[15]], "gas changed")
        if kind == anchor:
            check_native(step, data, kind, prior, after, j)
            if step-1 in elapsed:
                previous = elapsed[step-1]["rules"][kind]["emf"]["final"]
                require(abs(data["prior"]["translation"]-previous["translation"]) <= TOL,
                        "shifted seed changed")
        elapsed[step] = data
    return witness, elapsed


def mesh(n, jobs):
    prior = archive(n)
    trials = {}
    for pair in FULL:
        job = jobs[f"n{n}-{pair}"]
        witness, trial = authenticated(job, pair, n, prior)
        if not trials:
            saved = witness
            (digest,) = re.findall(r"^([0-9a-f]{64})  frames.bin.xz$", job["progress"], re.M)
        require(saved == witness, "paired state changed")
        trials[pair] = trial
    for k in trials["dd"]:
        for a, b in (("dd", "dl"), ("ld", "ll")):
            agree(trials[a][k], trials[b][k])
    return dict(saved, frames_xz=digest, prior_error=prior["frame_error"]), trials
