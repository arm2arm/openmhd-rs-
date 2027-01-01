"""One decision per side and interval. Distinguish shared fluxes from native pressure-only work."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from piece import TOL, check, save

METHODS = ("evolved", "guarded", "limited")
ERRORS = ("density", "velocity", "heat", "pressure")


def read(name, digest=None):
    raw = Path(name+".json").read_bytes()
    check(digest is None or sha256(raw).hexdigest() == digest, "case digest")
    return json.loads(raw)


def jobs(name, tags):
    data = read(name)
    check(data["cpu"] == data["threads"] == 1 and data["memory"] == "2Gi", "worker")
    check(set(data["runs"]) == set(tags), "inventory")
    for tag, row in data["runs"].items():
        check("status 0\n" in row["receipt"] and row["args"][-1] == tag, "successful command")
        check(sha256(row["progress"].encode()).hexdigest() == row["output_sha256"]
              and row["output_sha256"]+"  progress" in row["receipt"], "captured output")
        if name == "controls":
            check(row["progress"].startswith("PASS "+tag), "algebra")
        else:
            check(row["outputs"][tag+".json"]+"  summary.json" in row["receipt"]
                  and row["progress"].startswith("MATCH "+tag), "replay output")
    return data["runs"]


def percent(new, old):
    check(new >= 0 and old > 0, "positive comparison")
    return 100*(new/old-1)


def changes(work):
    return {k: percent(work[k], work["native"]) for k in METHODS}


def compare(row, count, index, offset):
    check(row["index"] == index and row["samples"] == count and len(row["quarters"]) == 4,
          "complete crossing")
    check(row["start"]["parcels"] == 1+count*offset and
          row["finish"]["parcels"] == 1+count*(offset+1), "ordered material history")
    residual = {k: row[k] for k in ("original", "closure", "flux_residual", "pressure_error",
                                     "measured", "boundary")}
    check(max(residual.values()) <= TOL, "conservation or native scores")
    mismatch = row["mismatch"]["power_error"]
    work, profiles = row["work"], row["profile"]
    check(sum(work["at_target"].values()) == count, "front samples")
    reasons = []
    for mode in METHODS:
        if work["total"][mode] >= work["total"]["native"]:
            reasons.append(mode+" work")
        for key in ERRORS:
            if profiles[mode][key] > profiles["native"][key]+TOL:
                reasons.append(mode+" "+key)
    if mismatch > TOL:
        reasons.append("face work")
    for key in ("up", "persistent_down", "swept", "mixed"):
        if row["entropy"][key]["losses"]:
            reasons.append("entropy "+key)
    for mode in METHODS[1:]:
        if not work["changed"][mode].get("0", 0):
            reasons.append(mode+" no true changes")
    k = row["variance"]
    if abs(k["evolved"]-k["exact"]) >= abs(k["native"]-k["exact"]):
        reasons.append("variance")
    q = [changes(v["total"]) for v in row["quarters"]]
    return dict(failures=reasons, residual=residual, mismatch=row["mismatch"], entropy=row["entropy"],
                total=changes(work["total"]), target=changes(work["crossing"]),
                outside=changes(work["outside"]), quarters=q,
                profiles={mode: {key: percent(profiles[mode][key], profiles["native"][key])
                                 for key in ERRORS} for mode in METHODS},
                variance={mode: k[mode]/k["exact"] for mode in ("native", "evolved")},
                offset=row["offset"], kinetic=row["kinetic_range"], status=work["at_target"],
                sweeps=work["sweeps"], jump_difference=row["jump_difference"],
                transfer=row["transfer"], corrected=work["changed"])


def span(values):
    return [min(values), max(values)]


def inventory(rows):
    def ranges(parent, keys):
        return {key: span([row[parent][key] for row in rows]) for key in keys}

    def intervals(parent, mode):
        return {k: span([row[parent][mode][k] for row in rows]) for k in rows[0][parent][mode]}

    counts = Counter(k for row in rows for k in row["failures"])
    totals = {k: sum((Counter(row[k]) for row in rows), Counter()) for k in ("status", "sweeps")}
    corrections = {k: sum((Counter(row["corrected"][k]) for row in rows), Counter())
                   for k in METHODS[1:]}
    sources = {k: ranges(k, METHODS) for k in ("total", "target", "outside")}
    losses = {key: sum(row["entropy"][key]["losses"] for row in rows) for key in rows[0]["entropy"]}
    minima = {key: min(row["entropy"][key]["minimum"] for row in rows) for key in losses}
    errors = {mode: intervals("profiles", mode) for mode in METHODS}
    residual = {k: max(row["residual"][k] for row in rows) for k in rows[0]["residual"]}
    return dict(failures=counts, passed=sum(not row["failures"] for row in rows), **totals, **sources,
                losses=losses, minimum=minima, profiles=errors, residual=residual, corrected=corrections,
                mismatch=ranges("mismatch", ("power_error", "volume", "impulse")),
                variance=ranges("variance", ("native", "evolved")),
                offset=[min(r["offset"]["minimum"] for r in rows),
                        max(r["offset"]["maximum"] for r in rows)],
                kinetic=[min(r["kinetic"][0] for r in rows), max(r["kinetic"][1] for r in rows)],
                jump_difference=[min(r["jump_difference"][0] for r in rows),
                                 max(r["jump_difference"][1] for r in rows)],
                transfer=ranges("transfer", ("swept", "advected_energy", "pressure_work")),
                quarters=[intervals("quarters", k) for k in range(4)])


def main():
    tags = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
    jobs("controls", ("sharp", "translation", "riemann", "edges", "limiter"))
    verified = jobs("cases", tags)
    decisions = {}
    pairs, frames = 0, 0
    for tag in tags:
        _, size, cadence = tag.split("-")
        n, rate = int(size), int(cadence)
        raw = read(tag, verified[tag]["outputs"][tag+".json"])
        check(raw["tag"] == tag and set(raw["scores"]) == {"plus", "minus"}
              and raw["audit"]["pairs"] == 8*rate, "history identity")
        pairs += raw["audit"]["pairs"]
        frames += raw["audit"]["count"]
        for side, records in raw["scores"].items():
            check(len(records) == 2 and records[0]["finish"] == records[1]["start"],
                  "uninterrupted face")
            for idx, row in enumerate(records):
                decisions[tag+"-"+side+"-"+str(idx)] = compare(row, 4*rate, n//8+idx, idx)
        group = [v for k, v in decisions.items() if k.startswith(tag+"-")]
        stat = inventory(group)
        print(tag, "variance", stat["variance"]["evolved"], "work", stat["total"],
              "corrected", stat["corrected"], "errors", stat["failures"])
    check(len(decisions) == 24, "both sides, both crossings")
    all_scores = inventory(list(decisions.values()))
    advance = all_scores["passed"] == len(decisions)
    print("advance", advance, pairs, frames)
    for k, v in all_scores.items():
        print(k, v)
    save("summary.json", dict(advance=advance, audit=dict(pairs=pairs, frames=frames),
                              statistics=all_scores, comparisons=decisions))


if __name__ == "__main__":
    main()
