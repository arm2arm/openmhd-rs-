"""Replay the exact previously closed 128-cubed vortex endpoint."""
import gzip
import io
import json
from pathlib import Path
import resource
import sys
import time
import unittest

import numpy as np
from reference import pin, verified
from review_athena_refinement import restrict
from review_c03_fields import ct_endpoint, statistics

test_log = io.StringIO()
suite = unittest.defaultTestLoader.loadTestsFromName("test_c03_fields")
tests = unittest.TextTestRunner(stream=test_log, verbosity=2).run(suite)
if not tests.wasSuccessful() or tests.testsRun != 4:
    print(test_log.getvalue(), file=sys.stderr)
    raise SystemExit(1)

started = time.monotonic()
source = Path("uncertainty.json").read_bytes()
old = json.loads(source)
ext = old["extension"]
event = ext["endpoint"]
archive = verified(Path(sys.argv[1]), event["compressed_table"])
with gzip.GzipFile(fileobj=io.BytesIO(archive), mode="rb") as stream:
    grid, native = ct_endpoint(stream, ext["case"]["n"], event["time"], event["cycle"])
stats = {k: statistics(restrict(grid, int(k)), ext["case"]["fixture"]) for k in ("8", "16")}
if native != ext["diagnostics"] or any(stats[k] != old["common_grids"][k]["extension"] for k in stats):
    raise ValueError("streamed endpoint replay must reproduce native and both common-grid summaries exactly")
pins = {path.name:pin(path.read_bytes()) for path in sorted(Path(".").glob("*.py"))}
print(json.dumps(dict(schema="openmhd-c03-ct-streaming-reader-verification-v1",
                      prior_uncertainty=pin(source), prior_workflow=ext["workflow"], endpoint=event,
                      native=native, replayed_common_grids=[8,16], exact_replay=True,
                      tests=dict(total=tests.testsRun, log=test_log.getvalue()),
                      elapsed_seconds=time.monotonic()-started,
                      peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      python=sys.version.split()[0], numpy=np.__version__, sources=pins,
                      physical_C03=False),
                 indent=2, sort_keys=True, allow_nan=False))
