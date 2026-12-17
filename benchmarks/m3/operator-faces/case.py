"""Run one Open MPI rank in the selected operator and restart mode."""
import os
import sys

from rank import child


if __name__ == "__main__":
    if sys.argv[1] != "child":
        raise ValueError("launch via the allocation wrapper")
    if "serial" not in sys.argv:
        mode = os.environ["MHD_OPERATOR"]
        i = sys.argv.index("--first-ring-keys")
        sys.argv[i] = {"control": "--first-ring-keys", "shared": "--shared-operator-faces",
                       "audit": "--audit-operator-faces"}[mode]
        method = os.environ["MHD_REBUILD"]
        if method != "fresh":
            j = sys.argv.index("irregular")
            if not sys.argv[j-1].startswith("--restart-reader="):
                raise ValueError("missing collective reader")
            sys.argv.insert(j, "--audit-restart" if method == "audit" else "--owner-restart")
    child()
