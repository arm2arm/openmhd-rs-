"""Cross-check two independent builds on the short campaign, in code units."""
import argparse
import json
from pathlib import Path

import numpy as np

from review import one, score
from run import jobs, require


def compare(first, second):
    results = [score(folder, "short", 2) for folder in (first,second)]
    require(all(r["passed"] for r in results), "short review")
    comparisons = {}
    for label, job in jobs("short").items():
        (_, a, left), (_, b, right) = [one((folder,label,job)) for folder in (first,second)]
        require(a["binary"] != b["binary"], "independent builds")
        for key in ("events","cell_closes","riemann_calls","projections","posts","mixed_posts",
                    "samples","pending_peak","mixed_intervals","syncs"):
            require(a.get(key)==b.get(key), "clock discrepancy")
        comparisons[label] = dict(identical_trace=a["trace"]==b["trace"],
                                  max_absolute={k:float(np.max(np.abs(v-right[k])))
                                                for k,v in left.items()})
    return dict(first=results[0], second=results[1], differences=comparisons)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("first", type=Path)
    cli.add_argument("second", type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.first,args.second), allow_nan=False, indent=2))
