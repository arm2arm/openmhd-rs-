"""Add the selected reconstruction mode to a single Open MPI rank."""
import os
import sys

from rank import child


if __name__ == "__main__":
    if sys.argv[1] != "child":
        raise ValueError("launch via the allocation wrapper")
    variant = os.environ["MHD_REBUILD"]
    if variant in ("audit", "distributed"):
        i = sys.argv.index("irregular")
        if not sys.argv[i-1].startswith("--restart-reader="):
            raise ValueError("missing collective reader")
        sys.argv.insert(i, "--audit-restart" if variant == "audit" else "--owner-restart")
    elif variant not in ("control", "fresh"):
        raise ValueError("unknown reconstruction")
    child()
