"""Record the native code and child RSS using the Linux Python standard library."""
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

start = time.monotonic()
completed = subprocess.run(sys.argv[1:], check=False)
with Path("timing.json").open("x") as stream:
    json.dump({
        "returncode": completed.returncode,
        "elapsed_seconds": time.monotonic() - start,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    }, stream, sort_keys=True, indent=2, allow_nan=False)
    stream.write("\n")
raise SystemExit(completed.returncode if completed.returncode >= 0 else 128 - completed.returncode)
