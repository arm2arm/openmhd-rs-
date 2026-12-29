"""Audit the recorded Picard stop separately from the complete-release reader."""

import gzip
from hashlib import sha256
import json
import math

from release import HERE, experiment, load, original, prerequisites, require
import balance as b


MANIFEST = "18c9918124e5cf566464e6b80396468a264a3413c199ce7baae3eee6fab69e5b"
STOP = "collision-256-16"
ERROR = 'Error: "collision Picard iteration failed to converge"'


def prefix(packet, job, binary):
    n, rate, count = 256, 16, 1257
    require(job["return_code"] == 1 and job["inputs"] == {"solver": binary}
            and job["args"] == ["timeout", "1800", "./solver", "strain-collision", "256", "16"]
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["resources"] == ["x86_64", "1", "max 100000", "2147483648"]
            and job["compression"] == "gzip" and job["trailing_lfs_removed"] == 0
            and sha256(packet).hexdigest() == job["archived_sha256"], "failed collision identity")
    raw = gzip.decompress(packet)
    require(sha256(raw).hexdigest() == job["output_sha256"] and raw.endswith(b"\n")
            and b"\r" not in raw, "failed native digest")
    lines = iter(raw.decode("ascii").splitlines())
    require(next(lines) == "STRAIN_COLLISION_V1 256 16 4096", "partial header")

    def record(label, length):
        line = next(lines, "")
        require(line.startswith(label+" "), "missing "+label)
        fields = line[len(label)+1:].split(" ")
        require(len(fields) == length and all(b.NUMBER.fullmatch(t) for t in fields), label)
        values = tuple(map(float, fields))
        require(all(map(math.isfinite, values)), "nonfinite "+label)
        return values

    frames, snapshots, pairs, steps = {}, {}, [], []
    dt = 1/(8*n*rate)
    for j in range(count+1):
        if j:
            row = dict(zip(b.FIELDS, record(f"STEP {j}", len(b.FIELDS))))
            require(row["iterations"].is_integer(), "invalid iteration count")
            b.limits(row, snapshots[0]["energy"])
            previous = steps[-1]["entropy"] if steps else snapshots[0]["entropy"]
            require(row["entropy"]-previous >= math.log(row["min_ratio"])-1e-10, "entropy")
            steps.append(row)
        if j == 1 or j % 128 in (0, 127):
            require(next(lines, "") == f"FRAME {j}", "frame order")
            cells = [record(f"CELL {i}", 3) for i in range(n)]
            frames[j] = cells
            state = snapshots[j] = b.state(cells)
            if j == 0:
                require(all(x[:2] == y[:2] and abs(x[2]-y[2]) <= 1e-14
                            for x, y in zip(cells, b.initial(n))), "initial state")
                continue
            require(abs(state["energy"]-snapshots[0]["energy"]) <= 1e-11
                    and abs(state["momentum"]) <= 1e-11 and all(
                        abs(row[k]-state[k]) <= 1e-13 for k in b.SNAPSHOT), "frame balance")
            if j-1 in frames:
                pair = b.pair(frames[j-1], cells, dt, strain=True)
                require(all(abs(row[k]-pair[k]) <= (1e-15 if k == "max_work" else 1e-13)
                            for k in b.PAIRED), "pair balance")
                require(abs(state["entropy"]-snapshots[j-1]["entropy"]
                            -pair["predicted_entropy_change"]) <= 1e-10, "pair entropy")
                pairs.append(pair)
    require(next(lines, "") == ERROR and next(lines, None) is None
            and len(steps) == count and len(pairs) == 10 and len(frames) == 20,
            "changed failure or prefix")
    return dict(passed=False, failed_step=count+1, error=ERROR, completed_steps=count,
                scheduled_steps=n*rate, last_time=count*dt, last_saved_frame=max(frames),
                frames=len(frames), pairs=len(pairs), last_step=steps[-1],
                peak_accepted_iterations=int(max(r["iterations"] for r in steps)),
                max_energy_error=max(abs(r["kinetic"]+r["internal"]-snapshots[0]["energy"])
                                     for r in steps),
                min_pressure=min(r["min_pressure"] for r in steps),
                min_ratio=min(r["min_ratio"] for r in steps),
                max_pair_work_error=max(r["max_work"] for r in pairs),
                cumulative_heat=math.fsum(r["heat"] for r in steps))


def review():
    rust = prerequisites()
    directory = HERE/"rows"
    meta = load(directory/"provenance.json", MANIFEST)
    binary = original.inventory(meta, (p.name for p in directory.glob("*.txt.gz")))
    require(meta["runs"].keys() == original.CASES.keys() and all(meta[k] == rust[k] for k in
            ("revision", "source_tgz_sha256", "build_job", "profile", "lto", "codegen_units", "rustc")),
            "paired build identity")
    base = load(HERE.parent/"rows/provenance.json", experiment.RECEIPTS)
    cases, reference, differences = {}, {}, {}
    for key, (n, rate) in original.CASES.items():
        job = meta["runs"][key]
        require(job["group"] == "str27r" and job["name"] == f"om26-str27r-{key}.1", "workflow")
        packet = (directory/(key+".txt.gz")).read_bytes()
        if key == STOP:
            partial = prefix(packet, job, binary)
            continue
        raw = original.packet(packet, job, binary, n, rate, strain=True)
        case = experiment.measure(raw, n, rate, strain=True)
        cases[key] = dict(case, output_sha256=job["output_sha256"])
        data = (HERE.parent/"rows"/(key+".txt.gz")).read_bytes()
        old = original.packet(data, base["runs"][key], base["binaries"]["sheet-force"], n, rate)
        local = experiment.measure(old, n, rate, strain=False)
        reference[key] = dict(central=local["central"], plateau=local["plateau"],
                              metrics=experiment.metrics(local))
        differences[key] = experiment.changes(experiment.metrics(local), experiment.metrics(case))

    def trend(n, rate):
        a = original.key(n, rate)
        for k, r in ((2*n, rate), (n, 2*rate)):
            z = original.key(k, r)
            if a in cases and z in cases:
                yield dict(coarse=a, fine=z, delta=experiment.changes(
                    experiment.metrics(cases[a]), experiment.metrics(cases[z])))

    comparisons = [row for n, rate in original.CASES.values() for row in trend(n, rate)]
    require(len(cases) == 5 and len(comparisons) == 5, "incomplete comparisons")
    return dict(revision=meta["revision"], binary=binary, manifest_sha256=MANIFEST,
                cases=cases, local=reference, strain_minus_local=differences,
                comparisons=comparisons, exact_log_k_change=experiment.LOG_K,
                exact_variation=experiment.VARIATION, failed={STOP: partial}, passed=False)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
    raise SystemExit(1)  # The registered release failed even when the evidence replays.
