"""Audit ordered gas exchange on mixed ticks and the auxiliary grid handoffs."""
from mean_rows import census as field_census
from run import require


def census(doc):
    case = doc["case"]
    size, mode, n = case["ranks"], case["mode"], case["side"]**3
    # The control already distributes the field mean. Only the gas fold differs.
    field_case = dict(case, mode="trial") if mode == "control" else case
    mean = field_census(dict(doc, case=field_case))
    ticks = {"prefix": 2, "restart": 14}.get(mode, 16)
    offset = 2 if mode == "restart" else 0
    mixed = [t for t in range(1, ticks+1) if (t+offset) % 4]
    width = n if mode == "control" else (n+size-1)//size
    expected = [min(width, n-i) for i in range(0, n, width)]
    expected += [0]*(size-len(expected))
    ranks = []
    require(len(doc["ranks"]) == size and len(mixed) == mean["mixed"], "fold inventory")
    for rank, record in enumerate(doc["ranks"]):
        def read(name):
            rows = [list(map(int, s.split()[1:])) for s in record["diagnostics"]
                    if s.startswith(name+" ")]
            require([v[:2] for v in rows] == [[rank, t] for t in mixed], "fold clock")
            return [row[2:] for row in rows]
        fold, gas = read("FOLD"), read("GAS")
        for a, b in zip(fold, gas, strict=True):
            require(len(a) == 5 and min(a) >= 0 and a[:2] == b[:2] and a[1] == a[2]+a[4],
                    "fold producer")
        ranks.append(fold)
    imports = 0
    peak = 0
    for rows in zip(*ranks, strict=True):
        loads = [v[2]+v[3] for v in rows]
        require(sorted(loads) == sorted(expected), "fold coverage")
        require(sum(v[3]-v[4] for v in rows) == 0, "fold balance")
        imports += sum(v[3] for v in rows)
        peak = max(peak, max(loads))
    return dict(max_rows=peak, imports=imports, field=mean, mixed=len(mixed))


def compare(old, new, size, before, after):
    require(old["field"] == new["field"] and old["mixed"] == new["mixed"], "field stencil changed")
    # These fixtures succeed on the first 4³ auxiliary grid. Each 12-double
    # row travels once. One path and broadcast carry the running budget,
    # then another path and broadcast carry the 64 unnormalized corners.
    budget, grid = 128+11*8, 128+64*4*8
    control = 8*size+17+1696
    handoffs = old["mixed"]*(size-1)*(2*(budget+grid)-control)
    require(after-before == 96*(new["imports"]-old["imports"])+handoffs, "gas traffic")
