"""One REANA comparator control or an archive reduction, never an evolution."""
import math
import sys
from decimal import Decimal as D, localcontext

import reduce as wall
from collect import REFERENCE_HASH


def exercise(case):
    policy, layout, literals, _, _ = wall.inputs(wall.HERE / "incidents.jsonl")
    raw = (wall.HERE / "references.jsonl").read_bytes()
    wall.require(wall.sha(raw) == REFERENCE_HASH, "reference archive")
    rows = wall.records(raw, "reference")
    wall.inventory(rows, literals, "reference")
    if case == "archive":
        maxima = {}
        for name, row in rows.items():
            audit = wall.Audit()
            wall.check_reference(audit, wall.Incident(literals[name]), row, policy)
            wall.require(not audit.failed, name)
            for k, metric in audit.metrics.items():
                maxima[k] = max(maxima.get(k, D(0)), metric["scaled"])
        for k, v in sorted(maxima.items()):
            print(k, f"{v:.6E}")
        return
    q = wall.Incident(literals["rest-xp-0"])
    ref = (D(0), D(0))
    waves = [0, 0]
    # sqrt(539/300), rounded upward for the actual binary64 tangents.
    cf = math.sqrt(539 / 300)
    bound = D.from_float(cf)
    if bound * bound < q.g + q.b:
        bound = D.from_float(math.nextafter(cf, math.inf))
    below = D.from_float(math.nextafter(float(bound), -math.inf))
    wall.require(below * below < q.g + q.b <= bound * bound, "contact bracket")
    expect = []
    if case == "small":
        bound = D("0.125")
        expect = ["contact.fast_speed"]
    elif case == "reversed":
        try:
            wall.decode(layout, "pair", [D("1e-13"), D("-1e-13")], "waves")
        except ValueError as exc:
            wall.require(str(exc) == "waves: reversed pair", "wrong ordering diagnosis")
            return
        raise ValueError("reversed waves accepted")
    elif case == "nonzero":
        waves = [D("-1e-13"), D("1e-13")]
        expect = ["contact.zero_waves"]
    elif case == "low-fan":
        q = wall.Incident(literals["gas-xp-0"])
        r = rows["gas-xp-0"]
        ref = (q.a-q.cf, -(q.g*D(r["p"])/D(r["rho"])).sqrt())
        waves = [D.from_float(float(ref[0]) + 1e-13), ref[1]]
        bound = -waves[0]
        expect = ["state.cfl"]
    else:
        wall.require(case == "valid", "unknown control")
    pair = wall.decode(layout, "pair", waves, "waves")
    audit = wall.Audit()
    wall.check_signals(audit, q, {"waves": pair, "cfl": bound}, ref)
    wall.require(audit.failed == expect, f"unexpected verdict {audit.failed}")


if __name__ == "__main__":
    with localcontext() as context:
        context.prec = 400
        exercise(sys.argv[1])
    print("verified", sys.argv[1])
