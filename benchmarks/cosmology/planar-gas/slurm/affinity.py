"""Log the launcher affinity just before exec, leaving it unchanged."""

import json
import os
import socket
import sys

print(
    "binding",
    json.dumps(
        {"node": socket.gethostname().split(".")[0], "cpus": sorted(os.sched_getaffinity(0))}
    ),
    file=sys.stderr,
    flush=True,
)
os.execv(sys.argv[1], sys.argv[1:])
