"""Export measured midplanes from the original C03 CT uncertainty controls."""

import argparse
import gzip
import io
import json
from pathlib import Path
import sys
import time
import unittest

import numpy as np
from reference import pin, verified
from review_athena_refinement import restrict
from review_c03_fields import ct_endpoint, difference, midplane, statistics
from review_initial import require


COMPARISONS = {
    "blast": ("blast64.tab.gz", "blast64-timestep"),
    "vortex": ("vortex64.tab.gz", "vortex128-spatial"),
}


def read_grid(table_path, data, n):
    case, endpoint = data["case"], data["endpoint"]
    payload = verified(table_path, endpoint["compressed_table"])
    with gzip.GzipFile(fileobj=io.BytesIO(payload), mode="rb") as stream:
        grid, actual = ct_endpoint(stream, case["n"], endpoint["time"], endpoint["cycle"])
    require(actual == data["diagnostics"], "same cycle, pressure and CT divergence")
    return restrict(grid, n)


def compare(prior_path, reference_path, extension_path, n):
    raw = prior_path.read_bytes()
    receipt = json.loads(raw)
    require(receipt["schema"] == "openmhd-c03-ct-extension-uncertainty-v1"
            and receipt["physical_C03"] is False, "registered independent CT measurements")
    compiled = [receipt[key] for key in ("reference", "extension")]
    paths = (reference_path, extension_path)
    fixture = compiled[0]["case"]["fixture"]
    require(all(item["case"]["fixture"] == fixture and
                item["endpoint"]["time"] == compiled[0]["endpoint"]["time"] for item in compiled),
            "same fixture and physical time")
    grids = [read_grid(path, candidate, n) for path, candidate in zip(paths, compiled)]
    old = receipt["common_grids"][str(n)]
    reconstructed = {key: statistics(grid, fixture) for key, grid in zip(("reference", "extension"), grids)}
    l1 = difference(*grids)
    require(all(data == old[key] for key, data in reconstructed.items())
            and l1 == old["observed_l1"], "identical verified common-grid statistics and differences")
    side = []
    for item, grid in zip(compiled, grids):
        side.append(dict(case=item["case"], endpoint=item["endpoint"], workflow=item["workflow"],
                         native_diagnostics=item["diagnostics"], midplane=midplane(grid, fixture)))
    return dict(fixture=fixture, signed_map_difference="extension minus reference", data=side,
                observed_l1=l1, prior_uncertainty=pin(raw), exact_statistics_replay=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_archive", type=Path)
    parser.add_argument("extension_archive", type=Path)
    args = parser.parse_args()
    log = io.StringIO()
    outcome = unittest.TextTestRunner(stream=log, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromName("test_c03_fields"))
    if outcome.testsRun != 5 or not outcome.wasSuccessful():
        print(log.getvalue(), file=sys.stderr)
        return 1
    started = time.monotonic()
    fields = {
        label: compare(Path(f"uncertainty-{label}.json"), args.reference_archive / anchor,
                       args.extension_archive / candidate / "output/evolution/endpoint.tab.gz", 16)
        for label, (anchor, candidate) in COMPARISONS.items()
    }
    sources = {path.name: pin(path.read_bytes()) for path in sorted(Path(".").glob("*.py"))}
    print(json.dumps(dict(schema="openmhd-c03-ct-midplane-reference-replay-v1", comparisons=fields,
                          source_files=sources, controls=dict(count=outcome.testsRun, log=log.getvalue()),
                          elapsed_seconds=time.monotonic()-started, numpy=np.__version__,
                          physical_C03=False),
                     sort_keys=True, allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
