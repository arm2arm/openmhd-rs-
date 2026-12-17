"""Audit allocation during fit assembly, transport and velocity refresh."""
from adjacency_rows import recover as check_transport
from compare_checkpoints import histories, require
from plane_rows import without_timing
from stencil_open import cost, entries


def recover(doc):
    """Validate setup rows before removing only the two setup diagnostics."""
    data = without_timing(doc)
    spec = data["case"]
    ranks, cells, mode = spec["ranks"], spec["side"] ** 3, spec["mode"]
    count = {"prefix": 2, "restart": 14}.get(mode, 16)
    ticks = range(1, count+1)
    offset = 2 if mode == "restart" else 0
    reopen = [t for t in ticks if t+offset in (5, 9, 13)]
    require(mode in ("trial", "prior", "restart", "prefix"), "setup case")

    # Both modes now use the earlier restricted transport path. Reuse
    # its complete per-rank fit, incidence, recovery and clock checks.
    control = dict(doc, case=dict(spec, mode="trial")) if mode == "prior" else doc
    _, _, width = check_transport(control)
    state = {}
    totals = {t: [0]*3 for t in ticks}
    for i, record in enumerate(data["ranks"]):
        log = record["diagnostics"]
        planes = entries(log, "PLANES", i, ticks)
        setup = entries(log, "FITSETUP", i, ticks)
        refresh = entries(log, "OPENSETUP", i, reopen)
        transport = entries(log, "ADJACENCY", i, ticks)
        for t in ticks:
            count, sides, slots, size, restored, degree, samples, images, direct = setup[t]
            total = planes[t][0]
            require(restored == 0, "unexpected full recovery")
            require(size == width, "setup slot width")
            require(direct == 2*total and direct <= samples <= 256*cells and
                    images == 3*samples, "periodic identities")
            require(state.setdefault(t, setup[t][6:]) == setup[t][6:], "rank identities")
            if mode == "prior":
                require((count, sides, degree) == (cells, 2*total, 0) and sides <= slots,
                        "dense allocation")
            else:
                require(degree == 4*cells, "degree storage")
                require(setup[t][:5] == transport[t], "sparse setup changed at transport")
            if t in refresh:
                require(refresh[t] == setup[t-1], "reopened ownership")
            for j, v in enumerate([count, sides, slots*size+degree]):
                totals[t][j] += v
        record["diagnostics"] = [s for s in log if not s.startswith(("FITSETUP ", "OPENSETUP "))]
    require(len(data["ranks"]) == ranks, "rank count")
    return data, list(totals.values()), state


def audit(before, after):
    """Compare native histories, operator work, delivered bytes and key tables."""
    left, dense, keys = recover(before)
    right, local, other = recover(after)
    require(keys == other, "changed periodic identities")
    require(left["case"]["mode"] == "prior" and
            right["case"] == dict(left["case"], mode="trial"), "case pair")
    require(left["checkpoint"] == right["checkpoint"], "final checkpoint")
    right["case"] = left["case"]
    for a, b in zip(dense, local, strict=True):
        require(all(x >= y for x, y in zip(a, b, strict=True)), "increased allocation")
    for i, (a, b) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(a["trace"] == b["trace"], "rank history or intermediate checkpoint")
        require(cost(a["diagnostics"], i) == cost(b["diagnostics"], i), "receive total")
    histories(left, right)
