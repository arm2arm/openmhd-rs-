"""Audit one completed segment, in its data folder or in the archived copy."""
from math import dist, hypot, isclose, isfinite
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
TERMS = "WW WN NW NN Iw In Cw Cn X total".split()


def read(path):
    rows = [r.split() for r in path.read_text().splitlines()]
    assert all(len(r) == 26 and all(isfinite(float(x)) for x in r) for r in rows)
    result = {int(r[1]): r for r in rows}
    assert len(result) == len(rows)
    return result


def compare():
    old = read(HERE.parents[1] / "history-32.tsv")
    new = read(DATA / "history.tsv")
    assert set(new) == {140}
    delta = [i for i in range(26) if i != 12 and old[140][i] != new[140][i]]
    print("Physical columns matching the 8168 print", 25 - len(delta), "of 25")
    print("Differences, zero-based column, 8168, restart")
    for i in delta:
        print(i, old[140][i], new[140][i])
    print("Historical control", "MISMATCH, separate path only" if delta else "MATCH at printed precision")
    return new[140], not delta


def parse():
    lines = (DATA / "substeps.txt").read_text().splitlines()
    assert lines[0].startswith("START stationary=ok") and lines[-1] == "END 140"
    steps, checks, cells, terms = {}, {}, {}, {}
    for line in lines[1:-1]:
        tag, seq, *data = line.split()
        s = int(seq)
        if tag == "STEP":
            assert s not in steps and len(data) == 10
            assert all(len(bytes.fromhex(d)) == 32 for d in data[-2:])
            assert all(isfinite(float(x)) for x in data[:-2])
            assert int(data[7]) == 0
            steps[s] = data
        elif tag == "CHECK":
            assert s not in checks and len(data) == 4 and int(data[-1]) == 0
            checks[s] = (float(data[0]), int(data[1]), int(data[2]))
        elif tag == "CELL":
            i = int(data[0])
            assert len(data) == 8 and (s, i) not in cells
            for ids in data[-2:]:
                ring = list(map(int, ids.split(",")))
                assert i in ring and sorted(set(ring)) == ring and 0 <= min(ring) <= max(ring) < 32768
            assert all(isfinite(float(x)) for x in data[1:6])
            cells[s, i] = data[1:6]
        else:
            assert tag == "TERM" and len(data) == 10
            key = s, data[0]
            assert key not in terms and all(isfinite(float(x)) for x in data[1:])
            terms[key] = list(map(float, data[1:]))
    assert list(steps) == list(range(1, len(steps) + 1))
    assert list(checks) == [0, *steps]
    assert set(terms) == {(s, k) for s in checks for k in TERMS}
    assert sorted({int(d[0]) for d in steps.values()}) == list(range(131, 141))
    assert len({d[-2] for d in steps.values()}) == len(steps)
    return steps, checks, cells, terms


def main():
    end, matched = compare()
    steps, checks, cells, terms = parse()
    last = len(steps)
    assert round(float(steps[last][1]), 6) == float(end[0])
    assert isclose(terms[last, "NN"][1], float(end[16])/1e-14, rel_tol=1e-8)
    assert terms[0, "Iw"][1] == terms[0, "In"][1] == terms[0, "X"][1] == 0
    a = 0.125
    for s, (residual, outer, peak) in checks.items():
        if s:
            d = steps[s]
            assert outer == int(d[0]) and float(d[2]) > 0
            assert a < float(d[1]) and isclose(a * float(d[3]), float(d[1]), abs_tol=1e-14, rel_tol=0)
            a = float(d[1])
        assert peak == terms[s, "NN"][2]
        for k in TERMS:
            rms, size, i, count, at, projection, *v = terms[s, k]
            assert 0 <= rms <= size and 0 <= count <= 32768 and (s, i) in cells
            assert isclose(hypot(*v), at, rel_tol=1e-10, abs_tol=1e-13)
            axis = terms[s, "NN"][-3:]
            p = sum(x*y for x, y in zip(v, axis))/hypot(*axis)
            assert abs(p - projection) < 1e-10 * max(1, at)
        for k, x, y in (("Iw","NW","WW"), ("In","NN","WN"), ("Cw","WN","WW"),
                        ("Cn","NN","NW"), ("X","In","Iw"), ("X","Cn","Cw"), ("total","NN","WW")):
            diff = [u-v for u, v in zip(terms[s, x][-3:], terms[s, y][-3:])]
            assert dist(diff, terms[s, k][-3:]) < 1e-10 * max(1, terms[s, "NN"][1])
    print("Accepted substeps", last, "outer steps", list(range(131, 141)))
    print("Maximum vector closure residual", max(x[0] for x in checks.values()))
    print("Limiter counts W N", *(sum(int(d[i]) for d in steps.values()) for i in (5, 6)))
    print("First resolved on the measured path only, term, sequence, outer, a, peak row, max, cells")
    for k in TERMS[4:]:
        s = next((s for s in checks if terms[s, k][3]), None)
        if s is not None:
            row = terms[s, k]
            print(k, s, checks[s][1], steps[s][1] if s else 0.125, int(row[2]), row[1], int(row[3]))
        else:
            print(k, "unresolved")
    for s in (0, 1, last):
        peak = checks[s][2]
        print("Sequence", s, "driver peak row", peak, "rho pressure slip limited_W limited_N", *cells[s, peak])
        print("term RMS max row resolved_count norm_at_peak projection")
        for k in TERMS:
            print(k, *terms[s, k][:6])
    print("Attribution to 8168", "limited to matched endpoint summaries" if matched else "withheld")


if __name__ == "__main__":
    main()
