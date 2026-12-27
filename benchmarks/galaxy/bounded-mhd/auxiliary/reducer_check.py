"""REANA-only reducer check with one synthetic observation and two isolated faults."""

import json
import math
from copy import deepcopy
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

from compare import check
from oracle import PACKET, require, row


def enclose(x):
    """Bracket an exact rational by its adjacent binary64 values."""
    p = float(x)
    lo = math.nextafter(p, -math.inf) if p > x else p
    hi = math.nextafter(p, math.inf) if p < x else p
    return [lo.hex(), p.hex(), hi.hex()]


def center():
    # At the lower corner the only distances are 1/2 and 3/2. Construct the
    # synthetic wire record from literal keys without calling oracle.run.
    name = "center-000"
    _, case_hash = row("cases.jsonl", name)
    keys = row("words.jsonl", name)[0]["keys"]
    require(len(keys) == 64, "expected 64 center words")
    offsets = [tuple(-2*m - Q(s, 2) for m, s in zip(k[1:4], k[4:])) for k in keys]
    words = []
    for key, r in zip(keys, offsets):
        beta = [{Q(1, 2): Q(23, 48), Q(3, 2): Q(1, 48)}[abs(x)] for x in r]
        partners = [offsets.index(tuple(-x if j == axis else x for j, x in enumerate(r)))
                    for axis in range(3)]
        words.append(dict(key=key, partners=partners, r=list(map(enclose, r)),
                          beta=list(map(enclose, beta)), w=enclose(math.prod(beta)),
                          v=[enclose(j*s) for j, s in enumerate(key[4:], 1)]))
    data = dict(raw=True, node=[0, 0, 0], words=words, D=enclose(1),
                N=[enclose(0)]*3, S=list(map(enclose, (1, 2, 3))), u_relative=[enclose(0)]*3,
                W_lab=list(map(enclose, (.25, -.5, .125))),
                anchor_lab=list(map(enclose, (.875, -.75, 2.5625))))
    return dict(id=name, case_sha256=case_hash, outcome="value", data=data,
                registration_sha256=sha256((PACKET/"registration.json").read_bytes()).hexdigest())


def rejected(observation, reason):
    try:
        check(observation)
    except ValueError as exc:
        if str(exc) != reason:
            raise
        return "rejected"
    raise ValueError("accepted invalid observation: " + reason)


def exercise():
    valid = center()
    errors = check(valid)["enclosed_errors"]
    require(errors["D_relative"] == 0 and errors["normal_over_S"] == [0, 0, 0]
            and errors["weight_over_D"] > 0, "unexpected center diagnostics")
    bad_weight = deepcopy(valid)
    # Keep both the exact weight and the reported point in the enclosure.
    bad_weight["data"]["words"][0]["w"][2] = 1.0.hex()
    bad_partner = deepcopy(valid)
    bad_partner["data"]["words"][0]["partners"][0] = 0
    return {
        "center-000": "accepted",
        "bad-weight": rejected(bad_weight, "tolerance exceeded or unresolved"),
        "wrong-partner": rejected(bad_partner, "incomplete, unsorted or incorrectly paired reflection words"),
    }


if __name__ == "__main__":
    provenance = json.loads(Path("provenance.json").read_bytes())
    print(json.dumps(provenance | {"checks": exercise(), "passed": True}, sort_keys=True))
