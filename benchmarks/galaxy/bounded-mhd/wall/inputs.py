"""Serialize the incident data for W1–W5. No solution is used as input."""

from decimal import Decimal as D, localcontext
import json
from pathlib import Path


def incidents():
    gas = (D(0), D(0))
    mild = (D("0.2"), D("0.3"))
    yield "rest", mild, D(0), "contact"
    yield "recede", mild, D(-1), "fan"
    yield "double", mild, (D(1091) / 800).sqrt(), "shock"
    yield "gas", gas, -(D(5) / 3).sqrt(), "fan"
    for label, field in [("gas", gas), ("mixed", mild), ("strong", (D(200).sqrt(), D(0)))]:
        g = D(5) / 3
        b = sum(x*x for x in field)
        fast = (g + b).sqrt()
        vacuum = 3*g.sqrt() if not b else 2*(fast**3 - g*g.sqrt())/b
        if label == "strong":
            for key, factor in [("minus-small", "-0.1"), ("plus-small", "0.1"),
                                ("minus", "-1"), ("plus", "1"), ("ten", "10")]:
                yield key, field, fast*D(factor), "fan" if factor.startswith("-") else "shock"
            yield "half", field, -vacuum/2, "fan"
        else:
            yield label+"-edge", field, -vacuum, "threshold"
            yield label+"-gap", field, -vacuum-fast/10, "vacuum"


def transformed(axis, sign, speed, tangent):
    # The normal, first and second tangent form a right-handed signed permutation.
    out = [D(0)]*3
    out[axis] = sign*speed
    out[(axis+1)%3] = tangent[0]
    out[(axis+2)%3] = sign*tangent[1]
    return out


def packet():
    def bits(values):
        return [float(v).hex() for v in values]

    boosts = [(0, 0, 0), (2, -1, D("0.5")), (10, 7, -3)]
    for name, field, speed, branch in incidents():
        for axis in range(3):
            for sign in (-1, 1):
                normal = transformed(axis,sign,1,(0,0))
                velocity = transformed(axis,sign,speed,(D("0.3"),D("-0.4")))
                magnetic = transformed(axis,sign,0,field)
                for k, shift in enumerate(boosts):
                    key = "xyz"[axis] + ("p" if sign > 0 else "m")
                    yield dict(case=f"{name}-{key}-{k}", branch=branch, normal=bits(normal),
                               velocity=bits([v+b for v,b in zip(velocity,shift)]),
                               field=bits(magnetic), wall=bits(shift))


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 110
        rows = [json.dumps(row, sort_keys=True, separators=(",",":")) for row in packet()]
    Path(__file__).with_name("incidents.jsonl").write_text("\n".join(rows)+"\n", encoding="ascii")
