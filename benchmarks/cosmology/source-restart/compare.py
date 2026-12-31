"""Recompute the registered cross-layout checks from the archived REANA records."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path

from case import CASES, CHAINS, OLD, READS, WRITES, records, require
from checkpoint import inspect


ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
LIMIT = 1e-11


def digest(data):
    return sha256(data).hexdigest()


def old_records():
    active = json.loads((ROOT.parent / "active-k08-clocks" / "repeat.json").read_bytes())["mixed4"]
    require(digest(active["progress"].encode()) == active["output_sha256"], "active baseline")
    old = {"active4": records("active4", active["progress"])}
    for case, folder in [("stellar4", "stellar-mpi/evidence/rerun"), ("live4", "live-k08-mpi/evidence")]:
        directory = ROOT.parent / folder
        info = json.loads((directory / "receipts.json").read_bytes())
        rec, = [r for r in info if r["args"][-2:] == ["4", "divided"]]
        data = (directory / "divided4.txt").read_bytes()
        require(digest(data) == rec["output_sha256"], case + " baseline")
        old[case] = records(case, data.decode())
    return old


def load():
    jobs = json.loads((EVIDENCE / "receipts.json").read_bytes())
    require(set(jobs) == CASES, "workflow set")
    require(len({j["name"] for j in jobs.values()}) == len(CASES), "reused jobs")
    for field in ("solver", "mpi.tar"):
        require(len({j["inputs"][field] for j in jobs.values()}) == 1, "mixed " + field)
    require(len({j["source"] for j in jobs.values()}) == 1, "mixed sources")
    wrapper = digest((ROOT / "case.py").read_bytes())
    cases, files = {}, {}
    for case, job in jobs.items():
        out = job["progress"]
        lines = job["receipt"].splitlines()
        require(job["cpu"] == int(case[-1]) and job["threads"] == 1 and
                job["memory"] == "8Gi", case + " resources")
        require(job["args"] == ["timeout", "900", "python3", "-B", "case.py", case],
                case + " command")
        require(digest(out.encode()) == job["output_sha256"] and
                lines[-2:] == ["status 0", job["output_sha256"] + "  progress"] and
                out.splitlines()[-1] == "verified " + case, case + " output")
        require(job["inputs"]["case.py"] == wrapper and
                all(h + "  " + name in lines for name, h in job["inputs"].items()),
                case + " inputs")
        cases[case] = records(case, out)
        table, = [json.loads(s[6:]) for s in out.splitlines() if s.startswith("FILES ")]
        files[case] = {row["file"]: row for row in table}
        names = ["previous.bin"] if case in READS else []
        if case in WRITES:
            names.append("next.bin")
        if case == "mixed-corrupt3":
            names.append("corrupt.bin")
        require(sorted(names) == sorted(row["file"] for row in table), case + " file set")
        require(("previous.bin" in job["inputs"]) == (case in READS), case + " staging")

    checkpoints = {}
    for case in sorted(WRITES):
        checkpoint = lzma.decompress((EVIDENCE / (case + ".bin.xz")).read_bytes())
        checkpoints[case] = dict(bytes=len(checkpoint), pages=inspect(case, checkpoint, cases[case]))
        info = dict(bytes=len(checkpoint), sha256=digest(checkpoint))
        require(files[case]["next.bin"] == dict(info, file="next.bin"), case + " output file")
        for reader, source in READS.items():
            if source == case:
                require(files[reader]["previous.bin"] == dict(info, file="previous.bin") and
                        jobs[reader]["inputs"]["previous.bin"] == info["sha256"],
                        reader + " changed in transit")
        if case == "mixed-start4":
            changed = bytearray(checkpoint)
            offset = 3 * len(changed) // 4
            changed[offset] ^= 1
            require(files["mixed-corrupt3"]["corrupt.bin"] ==
                    dict(file="corrupt.bin", bytes=len(changed), offset=offset, sha256=digest(changed)),
                    "wrong corruption")
    historical = old_records()
    for case in OLD:
        require(cases[case] == historical[case], case + " changed previous control")
    return cases, checkpoints


def check_model(cases, mode):
    ref = cases[mode + "-reference4"]
    historical = cases["active4" if mode == "mixed" else "stellar4"]
    for field in ("BOX", "BINS", "HOLE"):
        require(ref[field] == historical[field], mode + " changed trajectory")
    worst = {}

    def close(label, x, y, scale=None):
        norm = abs(y) if scale is None else scale
        require(math.isfinite(x) and math.isfinite(y) and abs(x-y) <= LIMIT * norm,
                f"{case} step {i} {label} {x} vs {y}")
        error = abs(x-y) / norm if norm else 0.
        worst[label] = max(worst.get(label, 0.), error)

    initial = ref["BOX"][0]
    for case, run in cases.items():
        if not case.startswith(mode + "-"):
            continue
        for i, box in run["BOX"].items():
            base = ref["BOX"][i]
            total, expected = run["TOTAL"][i], ref["TOTAL"][i]
            require(len(box["hash"]) == 5 and all(box[k] == base[k] for k in ("hash", "a", "stars")),
                    f"{case} step {i} fields, forces, birth or count")
            require(total["start"] == 0.01 and all(total[k] == expected[k] for k in ("volumes", "repeated")),
                    f"{case} step {i} volumes or epoch")
            if i in run["BINS"]:
                require(run["BINS"][i] == ref["BINS"][i], case + " dark bins")
            for name in ("energy", "inventory", "momentum"):
                for x, y in zip(box[name], base[name], strict=True):
                    close(name, x, y)
            for x, y in zip(box["momentum"], initial["momentum"], strict=True):
                close("momentum_drift", x, y)
            for name, got, wanted in (("G3_last", box, base), ("G3_total", total, expected)):
                require(len(got["budget"]) == 19, name)
                binding = base["a"] * base["energy"][3]
                norm = max(abs(binding), abs(binding - wanted["budget"][13]))
                for j, (x, y) in enumerate(zip(got["budget"], wanted["budget"], strict=True)):
                    close(name, x, y, norm if i and j == 13 else None)
            mass = metals = 0.
            if i in run["HOLE"]:
                h, original = run["HOLE"][i], ref["HOLE"][i]
                require(h["hash"] == original["hash"] and h["state"] == original["state"],
                        f"{case} step {i} orbit or force")
                for name in ("last", "total", "sample"):
                    for x, y in zip(h[name], original[name], strict=True):
                        close("K08_" + name, x, y)
                mass, metals, active = h["state"][:3]
                dm, heat = h["last"][1:3]
                require(active == 0.0101 and h["total"][0] == 0.002, case + " seed")
                if i == 1:
                    require(dm == heat == 0 and h["last"][0] == 0.002, "seed energy")
                else:
                    require(dm > 0. and heat > 0., "missing accretion or heat")
                    close("feedback", heat, 0.005 * dm * 299792.458**2)
                close("hole_mass", mass, h["total"][0] + h["total"][1])
            gas, gas_z, stars, star_z = box["inventory"]
            close("mass_drift", gas + stars + mass, initial["inventory"][0])
            close("metal_drift", gas_z + star_z + metals, initial["inventory"][1] + total["budget"][5])
            if i:
                require(box["stars"] > ref["BOX"][i-1]["stars"] and box["budget"][15] > 0.,
                        f"{case} step {i} births")

    # Sum transfers twice, once on the continuous trajectory and once
    # with each accepted step taken from a different MPI invocation.
    for chain in ([mode + "-reference4"] * 3, CHAINS[mode]):
        stellar, sink = [0.] * 19, [0.] * 5
        for i, case in enumerate(chain, 1):
            run = cases[case]
            for j, x in enumerate(run["BOX"][i]["budget"]):
                if j != 15:  # SFR is a mean over physical time.
                    stellar[j] += x
            stellar[15] = stellar[1] * (1.e10 / 0.678) * (365.25 * 86400.) / stellar[0]
            for x, y in zip(run["TOTAL"][i]["budget"], stellar, strict=True):
                close("G3_sum", x, y)
            if mode == "mixed":
                hole = run["HOLE"][i]
                for j, x in enumerate(hole["last"]):
                    sink[j] += x
                for x, y in zip(hole["total"], sink, strict=True):
                    close("K08_sum", x, y)
    return dict(max_relative=worst, stars=[b["stars"] for b in ref["BOX"].values()])


def compare():
    cases, checkpoints = load()
    return dict(workflows=len(cases), checkpoints=checkpoints,
                models={k: check_model(cases, k) for k in CHAINS})


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2))
