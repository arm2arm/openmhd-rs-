"""Run the single solver process and record its peak memory in Linux KiB."""

import json
from pathlib import Path
import resource
import subprocess
import sys
import time

receipt, executable, *argv = sys.argv[1:]
start = time.monotonic()
result = subprocess.run([executable, *argv], check=False)
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
Path(receipt).write_text(json.dumps({
    "argv": [executable, *argv],
    "returncode": result.returncode,
    "wall_seconds": time.monotonic() - start,
    "peak_rss_kib": usage.ru_maxrss,
    "user_seconds": usage.ru_utime,
    "system_seconds": usage.ru_stime,
}, indent=2) + "\n")
sys.exit(result.returncode if result.returncode >= 0 else 128 - result.returncode)
