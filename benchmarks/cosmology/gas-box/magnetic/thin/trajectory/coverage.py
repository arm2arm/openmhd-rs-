"""Check the small, committed 32³ records. Never advance or interpolate a state."""
import json
from math import isclose, isfinite, sqrt
from pathlib import Path

THIN = Path(__file__).resolve().parents[1]
FEEDBACK = THIN / "feedback"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def numbers(items, n):
    values = tuple(map(float, items))
    require(len(values) == n and all(map(isfinite, values)), "invalid numeric row")
    return values


def history(path):
    rows = [numbers(line.split(), 26) for line in path.read_text().splitlines()]
    require(rows[0][:2] == (1/64, 0), "initial epoch")
    for x, y in zip(rows, rows[1:]):
        require(x[0] < y[0] and x[1] < y[1] and y[1].is_integer(), "clock order")
    return {r[0]: r for r in rows}


def coverage(name, trace, rows):
    data = json.loads(trace.read_text())
    if name == "original":
        epochs = data
    else:
        require(not data["complete"] and not data["admission"], "stop lost")
        require("stronger than what its damping was tested with" in
                (trace.parent / "stop.txt").read_text(), "guard lost")
        epochs = data["epochs"]
    require(len(epochs) == {"original": 13, "8168": 9, "8180": 8}[name], "epoch count")
    steps = [e["step"] for e in epochs]
    require(steps[0] == 0 and len(set(steps)) == len(steps), "duplicate step")
    print(name, "saved steps", *steps)
    print("  pairs  start:end / missing outer states / sorts")
    for a, b in zip(steps, steps[1:]):
        require(b > a + 1, "adjacent epochs require a new coverage review")
        print(f"  {a}:{b} / {b-a-1} / {b//64 - a//64}")
    for e in epochs:
        r = rows[round(e["a"], 6)]
        require(r[1] == e["step"] and isclose(r[16]/1e-14, e["peak"], rel_tol=1e-8),
                "history and snapshot disagree")
        key = f'{e["a"]:.4f}'
        require({f"a-{key}.bin", f"a-{key}.field", f"b-{key}.bin"} <= e["sha256"].keys(),
                "missing state digest")
    if name != "original":
        last = list(rows.values())[-1]
        print(f"  guard after printed step {last[1]:.0f}, a={last[0]}, ratio={last[19]}")
    return epochs


def read_probe(text, expected):
    static, controls = text.split("case local speed step ")
    result = {}
    for line in static.splitlines()[1:]:
        path, fit, *items = line.split()
        key = (path, fit)
        require(key not in result, "duplicate static row")
        r = numbers(items, 10)
        require(r[-1] == 0 and r[1] > 0 and r[3] > 0 and r[2] >= 0, "missing fit")
        require(all(r[k].is_integer() and 0 <= r[k] < 32**3 for k in (4, 7)), "cell")
        result[key] = r
    require(result.keys() == expected, "static coverage")
    seen = set()
    rest = transverse = 0
    for line in controls.splitlines()[1:]:
        case, local, speed, step, *items = line.split()
        key = case, local, int(speed), int(step)
        require(key not in seen, "duplicate boost row")
        seen.add(key)
        r = numbers(items, 7)
        require(r[-1] == 0 and r[-2] >= 0, "boost fit")
        if speed == "0":
            rest = max(rest, r[-2])
        elif case == "transverse":
            transverse = max(transverse, r[-2])
    require(seen == {(case, fit, speed, step) for case in ("parallel", "transverse", "archive")
                     for fit in ("false", "true") for speed in (0, 1)
                     for step in (0, 1, 16, 32, 64, 96) if case != "archive" or step <= 32},
            "boost coverage")
    require(max(rest, transverse) < 1e-10, "control failed")
    print("rest and transverse maximum RMS drift", rest, transverse)
    return result


def paired(traces):
    selected = {(f'{run}/a-{e["a"]:.4f}.bin', fit)
                for run, epochs in traces.items() for e in epochs[:9] for fit in ("wide", "near")}
    text = (FEEDBACK / "probe.txt").read_text()
    probe = read_probe(text, selected)
    # Check that a missing or duplicated row cannot create an apparent fit contrast.
    lines = text.splitlines(keepends=True)
    for replacement, message in (("", "static coverage"), (lines[1] * 2, "duplicate static row"),
                                 (lines[1].replace("1.00000000e0", "nan"), "invalid numeric row")):
        try:
            read_probe(lines[0] + replacement + "".join(lines[2:]), selected)
        except ValueError as exc:
            require(str(exc) == message, "unexpected rejection")
        else:
            raise ValueError("invalid static control accepted")
    print("missing, duplicate and nonfinite static records rejected")
    other = read_probe((FEEDBACK / "material-boost.txt").read_text(),
                       {k for k in selected if k[0].startswith("native32/")})
    require(all(probe[key] == row for key, row in other.items()), "static control changed")
    print("source step peak_W i_W rho_W peak_N i_N rho_N N/W rms_delta/rms_W "
          "pmax_W j_W rho_jW pmax_N j_N rho_jN")
    for run, epochs in traces.items():
        first = None
        for e in epochs[:9]:
            path = f'{run}/a-{e["a"]:.4f}.bin'
            w, n = (probe[path, mode] for mode in ("wide", "near"))
            require(w[0] == n[0] and w[2] == 0, "inconsistent potential or reference")
            if e["step"] == 0:
                require(w == n and w[:4] == (0, 1, 0, 1), "initial field")
            orig = w if run == "native32" else n
            require(isclose(orig[3], e["peak"], rel_tol=1e-8), "saved peak")
            ratio = n[3] / w[3]
            if first is None and ratio >= 2:
                first = e["step"]
            values = (*w[3:6], *n[3:6], ratio, n[2]/w[1], *w[6:9], *n[6:9])
            print(run, e["step"], *(f"{v:.9g}" for v in values))
        print(run, "first saved near/wide peak doubling", first)


def main():
    rows = history(THIN / "history-32.tsv")
    base = history(THIN.parent / "rows/magnetic-32-history.tsv")
    old = coverage("original", THIN / "baseline.json", base)
    local = coverage("8168", THIN / "local-trace.json", rows)
    coverage("8180", FEEDBACK / "trace.json", history(FEEDBACK / "history.tsv"))
    window = [e["step"] for e in local if 130 <= e["step"] <= 140]
    require(window == [130], "reassess trajectory coverage")
    print("8168 states in [130,140]", window)
    print("8168 printed rows in [130,140]", [int(r[1]) for r in rows.values() if 130 <= r[1] <= 140])
    paired({"native32": old, "local32": local})
    shared = [(r, base[a]) for a, r in rows.items() if a in base]
    print("matched printed a", len(shared), "of", len(rows))
    for label, col in (("peak", 16), ("rms", 13), ("pressure", 19)):
        seq = [(x[0], int(x[1]), int(y[1]), sqrt(x[col]/y[col]) if col == 13 else x[col]/y[col])
               for x, y in shared]
        for tag, threshold in (("first difference", lambda v: v != 1), ("first doubling", lambda v: v >= 2)):
            i = next(i for i, t in enumerate(seq) if threshold(t[3]))
            print(label, tag, "previous and current (a, 8168 step, original step, factor)", seq[i-1:i+1])
    print("8168 elapsed seconds between printed steps 130 and 140",
          round(rows[0.131633][12]-rows[0.125][12], 1))
    original = json.loads((THIN / "original.json").read_text())
    misses = [(i, round(row["factor"], 2), row["limit"]) for i, row in enumerate(original["arepo64"])
              if not row["passed"]]
    require(len(original["arepo64"]) == 13 and len(original["own64"]) == 6 and
            all(r["passed"] for r in original["own64"].values()) and
            misses == [(0, 1.72, 1.25), (1, 1.55, 1.25), (7, 2.04, 2.0)], "prior verdicts")
    print("archived 64³ failures (index, rounded factor, limit)", misses)
    print("BLOCKED: no per-substep trajectory or paired fields. No interpolation or interaction verdict.")


if __name__ == "__main__":
    main()
