"""Verify diagnostic inputs before invoking the unchanged wave case runner."""

import hashlib
import json
import os
from pathlib import Path

from reana_case import main


if __name__ == "__main__":
    case = json.loads(Path("case.json").read_bytes())
    allowed = {"MHD104_TRACE", "MHD104_GLOBAL_DENOM", "MHD104_LOCAL_DENOM",
               "MHD104_UNIFORM_MIDPOINT", "MHD104_REPLAY", "MHD104_MACRO_REPLAY"}
    env = case["diagnostic_env"]
    if env.keys() - allowed:
        raise ValueError("unrecognized diagnostic environment variable")
    for key in ("MHD104_REPLAY", "MHD104_MACRO_REPLAY"):
        if key in env:
            data = Path("clock.txt").read_bytes()
            if hashlib.sha256(data).hexdigest() != case["diagnostic_clock_sha256"]:
                raise ValueError("prescribed clock differs from registered input")
            env[key] = str(Path("clock.txt").resolve())
    os.environ.update(env)
    raise SystemExit(main())
