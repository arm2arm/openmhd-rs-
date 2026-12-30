"""Accounting omissions evaluated on the fixed ST1 archive."""

import json
import math
from pathlib import Path

from check import measure
from transfer import CASES, N

HERE = Path(__file__).resolve().parent


def sensitivities(record):
    frames = measure(record)["frames"]
    first = frames[0]
    scale = first["E"] - 2*first["W"]
    net_heat = math.fsum(f["Q"] for f in frames[1:])
    rows = [r for batch in record["end"]["history"] for r in batch]
    sn = record["start"]["constants"][2]
    extra = 0.1*sn*math.fsum(r["formed"] for r in rows)
    # Each parent has the same fixed magnetic energy before each transaction.
    debit = first["B"]/N * math.fsum(r["dm"]/(r["m"]+r["dm"]) for r in rows)
    return dict(energy_scale=scale, sn_heat=extra, spurious_field_loss=debit,
                omit_jump=abs(frames[-1]["E"]-first["E"]-net_heat)/scale,
                debit_field=debit/scale, duplicate_sn=extra/scale)


if __name__ == "__main__":
    print(json.dumps({c: sensitivities(json.loads((HERE / "rows" / (c+"1.txt")).read_bytes()))
                      for c in CASES}, indent=2, sort_keys=True, allow_nan=False))
