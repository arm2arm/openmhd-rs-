"""Check the registered cleaning and position continuations in one CI run."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from chain import manifest, measure, series
from origin_archive import review_paths
from replay import require

# W37–48 also have dedicated tests for the opening links and signed turns.
# CI checks their scalar summaries again when traversing the longer chain.
BATCHES = (
    "40-20261215", "44-20261215", "48-20261215", "52-20261215",
    "56-20261215", "60-20261215", "64-20261215", "68-20261215",
    "72-20261215", "76-20261215", "80-20261216", "84-20261216",
    "88-20261216", "92-20261220", "96-20261220",
)


def plan(root, through, batches=BATCHES):
    ends = [int(tag.split("-")[0]) for tag in batches]
    require(through >= 52 and through % 4 == 0 and
            ends == list(range(40, through+1, 4)), "incomplete continuation list")
    scalars = [root / ("b01-cleaning-w"+tag) for tag in batches]
    origins = {n: root / ("b01-origins-w"+tag)
               for n, tag in zip(ends, batches) if n >= 52}
    return scalars, origins


def check_scalars(scalars, through):
    # measure verifies every prior verification.json at its own boundary,
    # including both fits, job identity and recorder checkpoint continuity.
    last = scalars[-1]
    result = measure(last, through, scalars[:-1])
    require(result == json.loads((last/"verification.json").read_bytes()),
            "changed final cleaning decision")
    return result["intervals"], result["cell_stage_checks_per_fit"]


def check_origins(scalars, origins, through):
    # Rebuild the native manifest independently of the scalar process.
    folders, previous = series(scalars[-1], through, scalars[:-1])
    require(list(previous) == list(range(40, through, 4)), "wrong scalar boundaries")
    native = list(manifest(through))
    require([n for n, _, _ in native] == list(range(37, through+1)), "native coverage")
    endpoints = 0
    for end, root in origins.items():
        after = end-4
        result = review_paths(root, folders, native[after-36:end-36], after, end)
        require(result == json.loads((root/"verification.json").read_bytes()),
                f"changed position decision at W{end}")
        endpoints += result["endpoints"]
    require(endpoints == (through-48)*6, "missing position endpoints")
    return endpoints


def check(root, through, parallel):
    scalars, origins = plan(root, through)
    if parallel:
        # Only the small result counts cross the process boundary.
        with ProcessPoolExecutor(max_workers=1) as pool:
            future = pool.submit(check_scalars, scalars, through)
            endpoints = check_origins(scalars, origins, through)
            intervals, checks = future.result()
    else:
        intervals, checks = check_scalars(scalars, through)
        endpoints = check_origins(scalars, origins, through)
    return intervals, checks, endpoints


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("through", type=int)
    cli.add_argument("--parallel", action="store_true", help="use two CPUs")
    args = cli.parse_args()
    intervals, checks, endpoints = check(args.root, args.through, args.parallel)
    print(f"W{args.through} verified {intervals} intervals, {checks} checks per fit, "
          f"{endpoints} position endpoints after W48")
