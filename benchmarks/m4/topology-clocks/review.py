"""Reduce complete topology-clocks traces. No dependencies outside Python 3."""
import hashlib
import json
import math
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def numbers(fields, count):
    values = list(map(float, fields))
    require(len(values) == count and all(map(math.isfinite, values)), "invalid numeric row")
    return values


def read_trace(data):
    lines = data.decode().splitlines()
    tag, path, field, frame = lines[-1].split()
    require(tag == "PASS" and frame in ("rest", "boost"), "incomplete run")
    require(field in ("uniform", "wave"), "field")
    require(path in ("smooth", "birth", "death", "cross", "shear", "offset", "fluid", "lloyd"),
            "path")
    branches, pairs, cells = [], [], []
    for line in lines[:-1]:
        tag, *x = line.split()
        if tag == "at":
            continue
        if tag == "BRANCH":
            level, steps, births, deaths, commits, mixed, deferred = map(int, x[:7])
            residual, uniform, gcl = numbers(x[7:], 3)
            require(level == len(branches) + 8 and steps >= 2**level, "clock coverage")
            require(mixed > 0 and 0 < commits < 27 * steps, "inactive cells")
            require(0 <= deferred <= steps * 27 - commits, "deferred count")
            require(0 <= residual <= 1e-10 and 0 <= uniform <= 1e-10 and 0 <= gcl <= 1e-12,
                    "budget, free stream or geometry")
            if path == "smooth":
                require(births == deaths == 0, "smooth topology")
            else:
                require(deferred > 0, "empty deferred register")
                require(path == "birth" or deaths > 0, "missing retirement")
                require(path == "death" or births > 0, "missing insertion")
            branches.append(dict(level=level, steps=steps, births=births, deaths=deaths,
                                 commits=commits, mixed=mixed, deferred=deferred,
                                 replay=residual, uniform=uniform, gcl=gcl))
        elif tag == "CONTACTS":
            level, count = map(int, x)
            row = branches[-1]
            require(row["level"] == level and "contacts" not in row, "contact level")
            require(0 <= count <= row["births"] + row["deaths"], "contact count")
            row["contacts"] = count
        elif tag == "PAIR":
            values = numbers(x, 3)
            require(min(values) >= 0 and max(values) <= 1e-4, "refinement")
            pairs.append(dict(zip(("signed", "gas", "field"), values)))
        elif tag == "CELL":
            require(int(x[0]) == len(cells), "cell order")
            values = numbers(x[1:], 11)
            require(min(values[:2]) > 0, "cell positivity")
            cells.append(values)
        else:
            raise ValueError("unexpected record " + tag)
    require(len(cells) == 27 and len(branches) == 3 and len(pairs) == 2, "missing evidence")
    if path in ("offset", "fluid", "lloyd"):
        require(all(b.get("contacts", 0) > 0 for b in branches), "no pending contact")
    if any("contacts" in b for b in branches):
        require(all("contacts" in b for b in branches), "missing contact level")
    div = [max(abs(c[k]) for c in cells) for k in range(8, 11)]
    return dict(case="-".join((path, field, frame)), branches=branches, pairs=pairs,
                divergence_max=div, sha256=hashlib.sha256(data).hexdigest()), cells


def compare(traces):
    results, rows = {}, {}
    for data in traces:
        case, cells = read_trace(data)
        name = case["case"]
        require(name not in results, "duplicate case")
        results[name], rows[name] = case, cells
    require(bool(results), "empty result")
    for name in sorted(rows):
        if not name.endswith("-boost"):
            continue
        rest = name[:-5] + "rest"
        require(rest in rows, "missing rest frame")
        delta = max(abs(a - b) for r, s in zip(rows[rest], rows[name])
                    for a, b in zip(r[:8], s[:8]))
        results[name]["boost_max"] = delta
        results[name]["boost_passed"] = delta <= 1e-8
    return results


if __name__ == "__main__":
    result = compare(Path(name).read_bytes() for name in sys.argv[1:])
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    if any(not entry.get("boost_passed", True) for entry in result.values()):
        raise SystemExit(1)
