"""Replay the C4 matrix and the deciding C3 families. No partial matrix gives a verdict."""

import contextlib
import csv
import gzip
import io
import itertools
import math
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import table  # noqa: E402

sys.path.insert(0, str(HERE.parents[1] / "paired-divergence"))
import verdict  # noqa: E402

FAMILIES = list(itertools.product(("standing", "travelling"), ("regular", "jitter"), ("fixed", "rigid", "sampled")))
CASES = [(*f, n) for f in FAMILIES for n in table.SIZES]
PRIOR = [c for c in CASES if c[-1] < 64 or c[2] != "sampled"]
HEADER = "case\tinterval\tstart\ttime\terror\tgain\tvolume\tsolve\tdensity\tpressure\tbudget\tmean"
NORMS = tuple(f"{op}_{kind}" for op in verdict.OPERATORS for kind in ("raw", "exact", "paired"))
HEADER += "\t" + "\t".join(NORMS)


def label(case, profile="lattice"):
    wave, mesh, motion, n = case
    return f"{wave}-{n}-{mesh}-{motion}-{profile}-{2*n}-3"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def endpoints(path, cases, profile):
    """Check identifiers, counts, finiteness and completeness before using the paired reducer."""
    names = {label(c, profile): c for c in cases}
    fields, diagnostics, stored = {}, {}, set()
    for line in path.read_text().splitlines():
        tag, name, key, *values = line.split()
        require(name in names, f"unexpected case {name}")
        case = names[name]
        values = list(map(float, values))
        require(all(map(math.isfinite, values)), f"nonfinite row {name}")
        if tag == "STORED":
            require(case not in stored and int(key) == 2 * case[-1] and len(values) == 1
                    and math.isclose(values[0], 1 / math.sqrt(14), rel_tol=1e-14),
                    f"invalid checkpoint {name}")
            stored.add(case)
        elif tag == "FIELD":
            require(case not in fields and int(key) == case[-1]**3 and len(values) == 1
                    and values[0] > 0, f"invalid field {name}")
            fields[case] = values[0]
        else:
            require(tag in ("PAIR", "WORST") and key in verdict.OPERATORS, f"bad diagnostic {name}")
            require(len(values) == (10 if tag == "PAIR" else 2) and min(values[:8]) >= 0,
                    f"invalid {tag} {name} {key}")
            slot = case, tag, key
            require(slot not in diagnostics, f"duplicate {slot}")
            diagnostics[slot] = values
    require(fields.keys() == set(cases), "incomplete field matrix")
    if profile == "lattice":
        require(stored == set(cases), "incomplete checkpoint metadata")
    pairs = {}
    for case, op in itertools.product(cases, verdict.OPERATORS):
        require((case, "PAIR", op) in diagnostics, f"missing pair {case} {op}")
        pair = diagnostics[case, "PAIR", op]
        if profile == "lattice":
            require((case, "WORST", op) in diagnostics, f"missing maximum {case} {op}")
            require(diagnostics[case, "WORST", op][0] == pair[5], f"inconsistent maximum {case} {op}")
        pairs[case, op] = pair
    return fields, pairs


def read_rows(directory, previous=False):
    profile = "averages" if previous else "lattice"
    path = table.ROWS if previous else directory / "evolved.txt"
    fields, pairs = endpoints(path, PRIOR if previous else CASES, profile)
    columns = HEADER.split("\t")
    if previous:
        columns.remove("mean")  # C3 did not print this diagnostic.
    filename = "c3-intervals.tsv.gz" if previous else "intervals.tsv.gz"
    records = {case: {} for case in CASES}
    cases = {label(c, profile): c for c in CASES}
    with gzip.open(directory / filename, "rt") as file:
        reader = csv.DictReader(file, delimiter="\t")
        require(reader.fieldnames == columns, "wrong interval columns")
        for words in reader:
            case = cases[words.pop("case")]
            i, n = int(words.pop("interval")), case[-1]
            row = {k: float(v) for k, v in words.items()}
            require(all(map(math.isfinite, row.values())), f"nonfinite interval {case} {i}")
            require(1 <= i <= 2*n and i not in records[case], f"invalid interval {case} {i}")
            require(math.isclose(row["time"], i / (2*n*math.sqrt(14)), rel_tol=1e-14),
                    f"wrong time {case} {i}")
            require(all(row[k] >= 0 for k in row if k != "gain"),
                    f"invalid norm {case} {i}")
            records[case][i] = row
    states = table.states()
    for case, steps in records.items():
        last = 2 * case[-1]
        if case not in fields:
            wave, mesh, motion, n = case
            status = states[wave, "displaced" if mesh == "jitter" else mesh, motion]
            require(status == f"stopped at {len(steps)}/{last}" and 0 < len(steps) < last,
                    f"mismatched stopped case {case}")
        require(set(steps) == set(range(1, len(steps) + 1)), f"incomplete intervals {case}")
        start = 0
        for i in range(1, len(steps) + 1):
            require(steps[i]["start"] in (start, i-1), f"invalid restart {case} {i}")
            start = steps[i]["start"]
        if case not in fields:
            continue
        require(len(steps) == last and steps[last]["error"] == fields[case], f"incomplete or mismatched {case}")
        endpoint = [v for op in verdict.OPERATORS for v in pairs[case, op][:3]]
        require([steps[last][k] for k in NORMS] == endpoint, f"divergence mismatch {case}")
    return fields, pairs, records


def paired(path, expected):
    """Use exactly the historical verdict, but never treat an interim result as a pass."""
    with contextlib.redirect_stdout(io.StringIO()) as output:
        failures = verdict.main([str(path)])
    complete = sum(line.startswith("VERDICT ") for line in output.getvalue().splitlines())
    require(complete == expected, f"incomplete divergence verdicts for {path}")
    return not failures


def earlier_pairs():
    """Only fixed and rigid C3 families decide. Keep four interim results out of the verdict."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "deciding.txt"
        lines = table.ROWS.read_text().splitlines(keepends=True)
        path.write_text("".join(line for line in lines if "-sampled-" not in line.split()[1]))
        return paired(path, 8)


def drift(steps):
    """Sum the largest printed drift of each segment, since the driver resets at restart."""
    maxima = {}
    for row in steps.values():
        start = row["start"]
        maxima[start] = max(maxima.get(start, 0), row["budget"])
    return sum(maxima.values())


def sound(row):
    return (row["density"] > 0 and row["pressure"] > 0 and row["volume"] <= 1e-12
            and row["solve"] <= 1e-9 and row["budget"] <= 1e-10)


def main(directory):
    fields, pairs, records = read_rows(directory)
    old, _, previous = read_rows(directory, previous=True)
    c3_ok = earlier_pairs()
    c4_ok = paired(directory / "evolved.txt", 12)
    rows = [r for steps in records.values() for r in steps.values()]
    print("| Wave | Sites | Motion | 8³ | 16³ | 32³ | 64³ | Order | Max budget | Max local divergence |")
    print("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for f in FAMILIES:
        wave, mesh, motion = f
        sites = "displaced" if mesh == "jitter" else mesh
        errors = {n: fields[(*f, n)] for n in table.SIZES}
        order = table.fitted(errors)
        budget = max(row["budget"] for n in table.SIZES for row in records[(*f, n)].values())
        largest = max(pairs[(*f, 64), op][5] for op in verdict.OPERATORS)
        if motion != "sampled":
            earlier = {n: old[(*f, n)] for n in table.SIZES}
            c3_ok &= (earlier[64] <= 0.02 and table.fitted(earlier) >= 1.8
                      and all(sound(row) for n in table.SIZES for row in previous[(*f, n)].values()))
        c4_ok &= errors[64] <= 0.02 and order >= 1.8 and budget <= 1e-10
        columns = " | ".join(f"{e:.3%}" for e in errors.values())
        print(f"| {wave} | {sites} | {motion} | {columns} | {order:.3f} | {budget:.3e} | {largest:.3e} |")
    c4_ok &= all(map(sound, rows))
    print()
    print(f"C3: {len(old)} periods, 4 stopped, {sum(map(len, previous.values()))} intervals including stops.")
    print(f"C4: {len(records)} periods, {len(rows)} intervals. "
          f"Minimum density {min(r['density'] for r in rows):.6g}, pressure {min(r['pressure'] for r in rows):.6g}.")
    print("C4 maxima: " + ", ".join(f"{k} {max(r[k] for r in rows):.3e}" for k in ("volume", "solve", "budget", "mean")))
    print(f"Max sum of segment budget maxima: C3 {max(map(drift, previous.values())):.3e}, "
          f"C4 {max(map(drift, records.values())):.3e}")
    print(f"Largest C3–C4 difference in printed field errors ({len(PRIOR)} pairs): "
          f"{max(abs(fields[c] - old[c]) for c in PRIOR):.3e}")
    shared = [(row, records[case][i]) for case in CASES for i, row in previous[case].items()]
    print(f"Across {len(shared)} shared intervals including stops, largest absolute differences:")
    for name, keys in (("field error", ("error",)), ("gain", ("gain",)), ("divergence RMS", NORMS)):
        changes = [abs(a[k] - b[k]) for a, b in shared for k in keys]
        print(f"{name}: {max(changes):.3e} ({sum(v != 0 for v in changes)}/{len(changes)} printed values differ)")
    raw_failures = set()
    for op in verdict.OPERATORS:
        groups = [[pairs[(*f, n), op] for n in verdict.MESHES] for f in FAMILIES]
        failed = {f for f, g in zip(FAMILIES, groups) if not g[0][0] > g[1][0] > g[2][0]}
        raw_failures.update(failed)
        order = min(verdict.slope(verdict.MESHES, [r[3] for r in g]) for g in groups)
        print(f"{op}: min scaled order {order:.3f}, max paired at 64³ {max(g[-1][4] for g in groups):.3%}, "
              f"raw falls in {len(groups) - len(failed)}/12")
    print(f"Raw RMS fails to fall on at least one operator in {len(raw_failures)}/12 families.")
    print(f"C3 fixed and rigid: {'PASS' if c3_ok else 'FAIL'}")
    print(f"C4 all families: {'PASS' if c4_ok else 'FAIL'}")
    print(f"C02: {'PASS' if c3_ok and c4_ok else 'FAIL'}")
    return not (c3_ok and c4_ok)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE))
