"""Stage the field handoff and source restart checks from the same binaries."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/"ultraviolet/paired/continuous"))
from prepare import stage

FIELD = {"root": ("field-cycle", "field-seed", "field-flags"),
         "mpi": ("field-mpi", "field-parent")}


if __name__ == "__main__":
    base, key = Path(sys.argv[1]), sys.argv[2]
    stage(base, key, FIELD[key], HERE/"driver.py")
    stage(base, key, ["mpi-resume" if key == "mpi" else "serial-resume"])
