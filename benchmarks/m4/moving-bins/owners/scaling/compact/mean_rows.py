"""Cross-check each ordered mean slice against the gas and field halos."""
from pathlib import Path
import sys

if Path(__file__).resolve().parent.name == "compact":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import require


def census(doc):
    case = doc["case"]
    n, size, mode = case["side"]**3, case["ranks"], case["mode"]
    offset = 2 if mode == "restart" else 0
    ticks = range(1, {"restart": 14, "prefix": 2}.get(mode, 16) + 1)
    mixed = [t for t in ticks if (t + offset) % 4]

    def rows(prefix, steps):
        ranks = []
        for rank, record in enumerate(doc["ranks"]):
            values = [list(map(int, line.split()[1:])) for line in record["diagnostics"]
                      if line.startswith(prefix + " ")]
            require([v[:2] for v in values] == [[rank, t] for t in steps], "field clock")
            ranks.append([v[2:] for v in values])
        return dict(zip(steps, zip(*ranks), strict=True))

    means = rows("MEAN", ticks)
    fields = rows("FIELD", mixed)
    gas = rows("GAS", mixed)
    maximum = extra = received = 0
    width = n if mode == "control" else (n+size-1)//size
    expected = [min(width, n-i) for i in range(0, n, width)]
    expected += [0]*(size-len(expected))
    for t, values in means.items():
        if t not in mixed:
            require(all(v == [0, 0] for v in values), "mean on common close")
            continue
        require(sorted(c for c, _ in values) == sorted(expected), "mean coverage")
        for group in (fields[t], gas[t]):
            require(sum(v[1] for v in group) == n and sum(v[3]-v[4] for v in group) == 0,
                    "incomplete field exchange")
        for (c, e), f, g in zip(values, fields[t], gas[t], strict=True):
            require(len(f) == len(g) == 5 and min(f+g) >= 0 and f[0] == g[0] == n
                    and f[1:3] == g[1:3] and 0 <= e <= c and f[3]-g[3] == e, "field imports")
            kept = f[2] + f[3]
            require(c <= kept <= n, "resident count")
            maximum = max(maximum, kept)
            received += f[3]
            extra += e
    return dict(max_rows=maximum, extra=extra, imports=received, mixed=len(mixed))


def compare(old, new, size, before, after):
    require(old["extra"]-new["extra"] == old["imports"]-new["imports"], "gas stencil changed")
    # Each interval except the last forwards one 144-byte sealed message.
    # All ranks send a byte count to each peer during each handoff.
    steps = new["mixed"]*(size-1)
    cost = steps*(144 + 8*size*(size-1))
    require(after-before == 40*(new["imports"]-old["imports"]) + cost, "handoff traffic")
