"""Stage the paired UV clocks from the already verified MPI build and C2 parents."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import stage

ARCHIVE = "ef912a87921b1c314d1ceb49791ec978ed134c122cd4ca3273cd310acb4a0af9"


def prepare(root, high, low):
    raw = (HERE.parent/"evidence/cases.json").read_bytes()
    if sha256(raw).hexdigest() != ARCHIVE:
        raise ValueError("unrecognized clock reference")
    history = json.loads(raw)["fine"]["volume"]["history"]
    base = [row["a"] for row in history]
    split = [x for a, b in zip([.2]+base, base) for x in ((a+b)/2, b)]
    for parent, label, seeds in ((high, "", (17, 18, 19)), (low, "low-", (17,))):
        for seed in seeds:
            for epochs in (base, split):
                pair = dict(epochs=epochs, seed=seed, archive=ARCHIVE)
                for case in ("fine", "zero"):
                    stage.stage(root, label+case, parent, pair=pair)


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
