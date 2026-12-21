"""One estimate using only the two sampled-potential curl replies."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import tarfile

import numpy as np

from audit_screen import cubic_words
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha


HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "quintic-stokes" / "observations.tar.gz"
DIGEST = "642ed9761f53c9399b9cc7584bb8097b6f177cd85e856f689f0d1d39c1ad91e4"


def replies(family, n):
    require(family in MONOMIALS and n in (8, 16) and sha(DATA) == DIGEST, "quintic source")
    with tarfile.open(DATA) as archive:
        raw = [archive.extractfile(f"{family}-n{n}/{key}.bin").read() for key in ("cubic", "quintic")]
    pins = [sha256(b).hexdigest() for b in raw]
    cubic, first = cubic_words(raw[0], pins[0], n)
    steps, residual = struct.unpack_from("<Qd", raw[1])
    require(steps <= 80 and 0 <= residual <= 5e-13, "spline collocation")
    fields = np.frombuffer(raw[1], dtype="<f8", count=6*n**3, offset=16).reshape(-1, 6)
    trace = np.frombuffer(raw[1], dtype="<f8", offset=16+48*n**3).reshape(-1, 3)
    require(np.isfinite(fields).all() and np.isfinite(trace).all(), "finite spline data")
    return cubic, first, fields[:, :3], fields[:, 3:], trace, pins


def estimate(cubic, quintic):
    require(cubic.shape == quintic.shape and cubic.ndim == 2 and cubic.shape[1] == 3
            and np.isfinite(cubic).all() and np.isfinite(quintic).all()
            and np.array_equal(cubic[:, 2], quintic[:, 2]), "axial field data")
    return (cubic-quintic).astype("<f8").tobytes()


def freeze(family, n):
    c, _, q, _, _, pins = replies(family, n)
    return dict(family=family, n=n, archive=DIGEST, cubic=pins[0], quintic=pins[1],
                estimate=sha256(estimate(c, q)).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("family", choices=MONOMIALS)
    cli.add_argument("n", choices=(8, 16), type=int)
    args = cli.parse_args()
    print(json.dumps(freeze(args.family, args.n), sort_keys=True))
