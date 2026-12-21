"""Replay external-field receipts from the original signed responses."""
import gzip
from hashlib import sha256
from pathlib import Path
import struct

import numpy as np

from m2b_o02 import face_divergence
from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import require
from m2c_shared_face_spatial import encode_fields
from review import decode


def replay(mesh, cov, n, field, previous, interior):
    if previous is None:
        raw = gzip.decompress(Path(interior).read_bytes())
    else:
        # The external observer writes the same six words per cell as
        # the two curl programs, with a different tagged binary header.
        tags = (b"periodic-external-field-divergence-v1", b"external", b"delivered-b-v1")
        header = b"".join(struct.pack("<Q", len(tag))+tag for tag in tags)
        rows = np.column_stack((field, previous)).astype("<f8")
        raw = header+struct.pack("<Q", n**3)+rows.tobytes()
    digest = sha256(raw).hexdigest()
    observed, response = decode(raw, digest, n)
    require(observed.tobytes() == field.astype("<f8").tobytes(), "archived field bytes")
    delta = float(np.max(abs(face_divergence(mesh, field) - response[:, 1])))/B_SCALE
    require(delta <= 1.e-12, "arithmetic face divergence")
    packet = encode_fields(mesh, field, BACKGROUND, cov)
    return response, dict(input=sha256(packet).hexdigest(), output=digest, gap=delta)
