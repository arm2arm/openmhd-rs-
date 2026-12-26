"""Apply PROTOCOL.md to FIELD and PAIR rows. usage: verdict.py [--fine | --flow] FILE...

--fine reads 32³, 64³ and 128³ for the localized amendment. --flow reads 8³,
16³ and 32³ for the waves of benchmarks/m2/flow-mesh."""
import math
import re
import sys
from pathlib import Path

OPERATORS = ("cell_ls", "face_mean", "face_limited")
MESHES = (16, 32, 64)


def family(label):
    """Family and mesh size. Stored labels also carry the macro count."""
    parts = label.split("-")
    if parts[0] in ("static", "localized"):
        return "-".join(parts[:2] + parts[3:]), int(parts[2])
    size = next(k for k, part in enumerate(parts) if part.isdigit())
    wave = "-".join(parts[:size])
    return "-".join(["evolved", wave, *parts[size + 1:size + 3]]), int(parts[size])


def slope(meshes, errors):
    x, y = [-math.log(n) for n in meshes], [math.log(e) for e in errors]
    a, b = sum(x) / len(x), sum(y) / len(y)
    return sum((u - a) * (v - b) for u, v in zip(x, y)) / sum((u - a) ** 2 for u in x)


def main(paths):
    fields, pairs = {}, {}
    fine = paths[:1] == ["--fine"]
    meshes = MESHES
    if paths[0] in ("--fine", "--flow"):
        paths, meshes = paths[1:], (32, 64, 128) if fine else (8, 16, 32)
    for path in paths:
        for line in Path(path).read_text().splitlines():
            words = line.split()
            if words[:1] == ["FIELD"]:
                # The order uses the absolute error, as in the registered gate.
                fields[family(words[1])] = float(words[3]), float(words[-1])
            elif words[:1] == ["PAIR"]:
                pairs[(*family(words[1]), words[2])] = [float(x) for x in words[3:]]
    failures = 0
    for name in sorted({key[0] for key in pairs}):
        local = name.startswith("localized")
        limit = .10 if local else .02
        if fine and not local:
            continue
        done = [n for n in meshes if (name, n) in fields]
        complete = done == list(meshes)
        if len(done) < 2:
            print(f"\nNO VERDICT {name} meshes={done}")
            continue
        checks = {}
        absolute, error = zip(*(fields[name, n] for n in done))
        print(f"\n{name}: field L1 " + " ".join(f"{e:.3%}" for e in error)
              + f", order {slope(done, absolute):.3f}")
        if complete and local:
            checks["field order"] = slope(done, absolute) >= 1.8
            checks["field error"] = error[-1] <= limit
        for operator in OPERATORS:
            rows = [pairs[name, n, operator] for n in done]
            raw, exact, pair, scaled, relative, largest, total, bad, gain, corr = zip(*rows)
            falls = all(a > b for a, b in zip(pair, pair[1:]))
            strict = all(a > b for a, b in zip(raw, raw[1:]))
            print(f"  {operator:12} raw " + " ".join(f"{v:.4f}" for v in raw)
                  + " | exact " + " ".join(f"{v:.4f}" for v in exact)
                  + " | pair " + " ".join(f"{v:.4f}" for v in pair)
                  + f" | order {slope(done, scaled):.2f} | relative {relative[-1]:.3%}"
                  + f" | max {max(largest[-1:]):.1e} | injected {bad[-1]:.2%}"
                  + f" | strict {'pass' if strict else 'fail'}")
            checks[f"{operator} falls"] = falls
            checks[f"{operator} response"] = all(.5 <= g <= 1.5 and c >= .75
                                                 for g, c in zip(gain, corr))
            if operator == "face_mean":
                checks["global sum"] = max(total) <= 1e-12
            if complete:
                checks[f"{operator} order"] = slope(done, scaled) >= 1.8
                checks[f"{operator} size"] = relative[-1] <= limit
                if not local:
                    checks[f"{operator} largest"] = largest[-1] <= 1e-2
                    checks[f"{operator} injection rejected"] = bad[-1] > limit
        wrong = [k for k, good in checks.items() if not good]
        failures += bool(wrong)
        state = "FAIL " + re.sub(r"[\[\]']", "", str(wrong)) if wrong else "pass"
        print(f"{'VERDICT' if complete else 'INTERIM'} {name} meshes={done} {state}")
    return failures


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
