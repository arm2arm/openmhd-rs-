"""Replay both induction budgets and reconstruct each native fixed-tube output."""

import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
REVISION = "c43b318d22dccc6d6b5ec6b55d5d66dba24ec885"
BASE = "8a5c3122c58e33b1661b5ad8a94b04e9f5565e90146775d22a79de27f53f6529"
PRIOR = {64: ("short.json", "9289adaab121a7e83841dc607b1a689859d562d0c1d6f30d6372283647aa9068"),
         512: ("results.json", "aa8011308262a65b8fe73a689ce9b6511ab8dd9a878949ed93119af5c94b29ba")}
GROUP = {64: "ind27a", 512: "ind27b"}
PROFILES = ("drift", "resolved", "cold", "compact", "linear", "screened")
FIELDS = ("old", "target", "closed", "geometry", "raw", "correction", "face", "absolute",
          "cross", "square", "gap_rms", "axis_rms", "target_axial", "closed_axial",
          "component_error", "cell_energy_error")
HASHES = ("old_field", "target_field", "closed_field", "geometry_raw", "exchanges")
TRANSFERS = ("geometry", "raw", "correction", "face", "absolute", "cross", "square")
LOCAL, TOTAL = 1e-11, 1e-10


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate key")
    return obj


def pinned(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"source changed {path.name}")
    return data


def command(profile, steps):
    return ["timeout", "5400", "./solver", "faces-audit", profile, str(steps), "4"]


def interleave(original, packet, steps):
    """Only two complete T lines immediately before each S i 0 may differ."""
    lines = packet.splitlines(keepends=True)
    require(len(lines) == 2*steps, "incomplete T stream")
    out = bytearray()
    start = count = 0
    for hit in re.finditer(rb"^S ([0-9]+) 0 ", original, re.MULTILINE):
        count += 1
        require(count <= steps and int(hit[1]) == count, "original step order")
        out.extend(original[start:hit.start()])
        start = hit.start()
        for stage in range(2):
            line = lines[2*(count-1)+stage]
            require(line.startswith(f"T {count} {stage} ".encode())
                    and line.endswith(b"\n") and b"\r" not in line, "T row order or ending")
            out.extend(line)
    require(count == steps, "missing original steps")
    out.extend(original[start:])
    return bytes(out)


def restore(key, job, packet):
    """Recover the output before any recorded terminal blank lines."""
    profile, length = key.split("-")
    steps = int(length)
    require(profile in PROFILES and steps in PRIOR and job["group"] == GROUP[steps]
            and job["args"] == command(profile, steps) and job["reconstruction"] == "faces-before-s0-v1",
            "unknown induction stream")
    directory = HERE.parent/"rows"
    base = json.loads(pinned(directory/"provenance.json", BASE), object_pairs_hook=unique)
    run = base["runs"][key]
    original = gzip.decompress(pinned(directory/(key+".txt.gz"), run["archived_sha256"]))
    require(digest(original+b"\n"*run["trailing_lfs_removed"]) == run["output_sha256"]
            == job["base_output_sha256"], "original stdout")
    return interleave(original, packet, steps)


def receipt(directory, key, job, binary):
    arch, cores, _, memory = job["resources"]
    require(job["inputs"] == {"solver": binary} and job["cpu"] == job["threads"] == 4
            and job["memory"] == "8Gi" and job["return_code"] == 0
            and job["trailing_lfs_removed"] in (0, 1)
            and arch == "x86_64" and int(cores) > 0 and memory == "8589934592", "resources or build")
    packet = pinned(directory/(key+".txt"), job["archived_sha256"])
    raw = restore(key, job, packet)
    require(digest(raw+b"\n"*job["trailing_lfs_removed"]) == job["output_sha256"], "native stdout")
    return packet


def parse(line, step, stage, initial):
    words = line.decode("ascii").split()
    require(len(words) == 26 and words[:5] == ["T", str(step), str(stage), "8192", "24576"],
            "stage identity or mesh counts")
    v = dict(zip(FIELDS, map(float, words[5:21])))
    require(all(map(math.isfinite, v.values())) and all(re.fullmatch("[0-9a-f]{64}", w)
                                                       for w in words[21:]), "invalid observation")
    require(min(v[k] for k in ("old", "target", "closed")) > 0
            and min(v[k] for k in FIELDS[9:]) >= 0 and v["absolute"] >= abs(v["face"]),
            "invalid norm or work")
    require(max(v["component_error"], v["cell_energy_error"]) <= LOCAL, "local residual")
    rms = math.sqrt(initial)
    require(v["axis_rms"] <= v["gap_rms"] + TOTAL*rms
            and abs(v["target_axial"]-v["closed_axial"]) <= v["axis_rms"] + TOTAL*rms
            and v["target_axial"] <= math.sqrt(v["target"]) + TOTAL*rms
            and v["closed_axial"] <= math.sqrt(v["closed"]) + TOTAL*rms, "axial bound")
    errors = (v["target"]-v["old"]-v["face"], v["closed"]-v["target"]-v["cross"]-v["square"],
              v["closed"]-v["old"]-v["geometry"]-v["raw"]-v["correction"],
              v["gap_rms"]**2-v["square"])
    v["budget_error"] = max(map(abs, errors))/initial
    require(v["budget_error"] <= TOTAL, "stage energy identity")
    v.update(zip(HASHES, words[21:]))
    return v


def summarize(packet, prior, steps):
    # All volumes are 16^-3 and sum to two. E0 equals the initial mean B².
    initial = prior["initial_mean_b2"]
    require(initial > 0 and math.isfinite(initial) and not prior["failed"], "prior verdict")
    frames = prior["history"]
    require([r["step"] for r in frames] == list(range(0, steps+1, 64))
            and frames[0]["energy_over_initial"] == 1
            and frames[0]["mean_abs_axial_over_initial_rms"] == 0, "frame schedule")
    rows = packet.splitlines()
    require(len(rows) == 2*steps, "stage count")
    pairs, history = [], []
    rms = math.sqrt(initial)
    previous = None
    for step in range(1, steps+1):
        p, c = (parse(rows[2*(step-1)+stage], step, stage, initial) for stage in range(2))
        require(p["old_field"] == c["old_field"] and p["old"] == c["old"], "Heun start")
        if previous is None:
            require(abs(c["old"]-initial) <= TOTAL*initial, "initial energy")
        else:
            require(c["old_field"] == previous["closed_field"]
                    and c["old"] == previous["closed"], "state continuity")
        previous = c
        pairs.append((p, c))
        if step % 64:
            continue
        frame = frames[step//64]
        energy = c["closed"]/initial
        axial = c["closed_axial"]/rms
        require(abs(energy-frame["energy_over_initial"]) <= TOTAL
                and abs(axial-frame["mean_abs_axial_over_initial_rms"]) <= TOTAL, "saved frame")
        sums = {k: math.fsum(corrector[k] for _, corrector in pairs)/initial for k in TRANSFERS}
        sums["closure"] = sums["cross"] + sums["square"]
        error = max(abs(energy-1-sums["face"]-sums["closure"]),
                    abs(energy-1-sums["geometry"]-sums["raw"]-sums["correction"]))
        require(error <= TOTAL, "cumulative closure")
        history.append(dict(step=step, energy_over_initial=energy, closed_axial_over_initial_rms=axial,
                            transfer_over_initial=sums, cumulative_error=error))
    stats = {}
    for name, stage in (("predictor", 0), ("corrector", 1)):
        stream = [pair[stage] for pair in pairs]
        maxima = {k: max(x[k] for x in stream) for k in
                  ("component_error", "cell_energy_error", "budget_error")}
        stats[name] = dict(first=stream[0], maxima=maxima,
                           max_gap_over_initial_rms=max(x["gap_rms"] for x in stream)/rms,
                           max_axis_gap_over_initial_rms=max(x["axis_rms"] for x in stream)/rms)
    return dict(initial_energy=initial, history=history, **stats)


def paired(drift, screened):
    def compare(stage):
        a, b = (case[stage]["first"] for case in (drift, screened))
        return {k: a[k] == b[k] for k in HASHES}

    p = compare("predictor")
    require(all(p[k] for k in HASHES if k != "closed_field"), "unmatched initial predictor")
    return dict(predictor_identical=p, corrector_identical=compare("corrector"))


def review(directory, through):
    cases, pairs, prefixes = {}, {}, {}
    binary = None
    for steps in PRIOR:
        if steps > through:
            break
        folder = directory/f"steps-{steps}"
        meta = json.loads((folder/"provenance.json").read_bytes(), object_pairs_hook=unique)
        if binary is None:
            binary = meta["binaries"]["inclined-tube"]
        require(re.fullmatch("[a-f0-9]{64}", binary) and meta["revision"] == REVISION
                and meta["binaries"]["inclined-tube"] == binary and meta["profile"] == "release"
                and meta["codegen_units"] == 16 and meta["lto"] == "off", "build mismatch")
        filename, pin = PRIOR[steps]
        reference = json.loads(pinned(HERE.parent/filename, pin), object_pairs_hook=unique)
        require(reference["passed"] and reference["through"] == steps
                and set(meta["runs"]) == {f"{p}-{steps}" for p in PROFILES}, "incomplete release")
        for profile in PROFILES:
            key = f"{profile}-{steps}"
            job = meta["runs"][key]
            prior = reference["cases"][key]
            packet = receipt(folder, key, job, binary)
            if steps == 64:
                prefixes[profile] = packet
            require(packet.startswith(prefixes[profile]) and job["base_output_sha256"]
                    == prior["output_sha256"], "prefix or reference drift")
            case = summarize(packet, prior, steps)
            cases[key] = dict(case, native_sha256=job["output_sha256"], t_sha256=digest(packet),
                              base_output_sha256=job["base_output_sha256"])
        pairs[str(steps)] = paired(cases[f"drift-{steps}"], cases[f"screened-{steps}"])
    return dict(revision=REVISION, binary=binary, through=through, cases=cases, paired=pairs,
                passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--through", required=True, choices=PRIOR, type=int)
    args = parser.parse_args()
    print(json.dumps(review(args.directory, args.through), sort_keys=True, indent=2, allow_nan=False))
