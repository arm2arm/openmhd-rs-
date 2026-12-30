"""Record CPU visibility before repeating the unchanged four-CPU cases."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

env = dict(os.environ)
del env["OMP_NUM_THREADS"]
evidence = dict(affinity=sorted(os.sched_getaffinity(0)),
                cpuset=Path("/sys/fs/cgroup/cpuset.cpus.effective").read_text().strip(),
                nproc=int(subprocess.check_output(["nproc"])),
                unrestricted=int(subprocess.check_output(["nproc"], env=env)))
if len(evidence["affinity"]) < 4:
    raise RuntimeError(evidence)
result = subprocess.check_output(sys.argv[1:])
evidence["output"] = hashlib.sha256(result).hexdigest()
print(json.dumps(evidence, sort_keys=True))
