"""Vector responses to midpoint clock updates and local step refinement."""
import argparse
from math import fsum, hypot, log, remainder
import json

from check import collect, ids, ranking, TARGET
from measure import impulses, rms

FIELDS = ("x", "q", "short", "pm")
MAIN = ("refresh-coarse", "hold-coarse", "refresh-hold")
SINGLE = ("only-hold", "refresh-except", "refresh-only", "except-hold", "interaction")
LOCAL = ("refresh-joint", "joint-finer", "finer-finest")


def vectors(states):
    return {i: {"x": rows[-1]["x1"], "q": rows[-1]["q1"],
                **dict(zip(("short", "pm"), impulses(rows)[:2]))} for i, rows in states.items()}


def contrast(values, key):
    # Positive signs first. The interaction equals the difference between
    # switching the particle last and switching it first.
    if key == "interaction":
        weights = {"refresh": 1, "hold": 1, "except": -1, "only": -1}
    else:
        left, right = key.split("-")
        weights = {left: 1, right: -1}

    def change(i, kind):
        result = [fsum(w * values[k][i][kind][axis] for k, w in weights.items()) for axis in range(3)]
        return [remainder(v, 100.) for v in result] if kind == "x" else result

    return {i: {f: change(i, f) for f in FIELDS} for i in ids()}


def summarize(data, neighbours, bins):
    values = {k: vectors(rows) for k, rows in data.items()}
    keys = [*MAIN, *(SINGLE if neighbours else ()), *LOCAL]
    keys.extend(k + "-finest" for k in values if k not in ("finer", "finest"))
    changes = {k: contrast(values, k) for k in keys}
    stats = {}
    for key, rows in changes.items():
        stats[key] = {"target": {f: hypot(*rows[TARGET][f]) for f in FIELDS},
                      "rms": {f: rms([hypot(*p[f]) for p in rows.values()]) for f in FIELDS}}
    ratios = {}
    for key in ("refresh-only", "except-hold", "interaction") if neighbours else ():
        ratios[key] = {}
        for group in ("target", "rms"):
            base = stats["refresh-hold"][group]
            ratios[key][group] = {f: stats[key][group][f] / base[f] if base[f] else None for f in FIELDS}
    widths = {k: [log(r["end"]/r["start"])/2**r["bin"] for r in series[TARGET]]
              for k, series in data.items()}
    return dict(records=sum(len(rows) for k, states in data.items() if k != "coarse"
                            for rows in states.values()),
                max_residual=max(r["residual"] for k, states in data.items() if k != "coarse"
                                 for rows in states.values() for r in rows),
                target=TARGET, neighbours=list(ranking(neighbours)), inventory=bins, widths=widths,
                stats=stats, residual_ratios=ratios, changes=changes)


def table(summary):
    print("contrast", "group", "dx_pc_h", "dq", "dshort", "dpm", sep="\t")
    for key, groups in summary["stats"].items():
        for group, row in groups.items():
            output = (1.e6*row["x"], row["q"], row["short"], row["pm"])
            print(key, group, *(f"{v:.12g}" for v in output), sep="\t")


def pairs(summary):
    print("rank", "id", "old", "new", "distance_kpc_h", "acceleration", sep="\t")
    for rank, row in enumerate(summary["neighbours"], 1):
        print(rank, row["id"], row["old"], row["new"], f'{row["distance"]*1.e3:.12g}',
              f'{row["force"]:.12g}', sep="\t")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--table", action="store_true")
    mode.add_argument("--pairs", action="store_true")
    options = cli.parse_args()
    result = summarize(*collect())
    if options.table:
        table(result)
    elif options.pairs:
        pairs(result)
    else:
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
