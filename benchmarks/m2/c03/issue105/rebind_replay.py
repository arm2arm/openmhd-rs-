"""Copy the pinned C03 endpoint into the diagnostic executable's restart envelope."""

import hashlib
from pathlib import Path
import struct
import sys

original, fresh, binary_pin, destination = map(Path, sys.argv[1:])
checkpoint_pin = '9b5173704c3cce6a5db2620751e860ed2ba6d13da95a577a8cca19de1cdae2d5'
archived_executable = 'a0a0370d3d9fa7a3065bc392d4bfe9df5238cf40c1e37709a7d834119f0057b4'
layout = 0x4D32_4333_0000_000B


def verified(path, program):
    body = path.read_bytes()
    assert hashlib.sha256(body[:-32]).digest() == body[-32:]
    envelope = struct.unpack_from('<16sQQQQQ', body)
    assert envelope == (b'OPENMHD-RESTART\0', layout, len(body) - 64, 0x4D32_4333_0000_0005, 0x4D32_4333_0000_0001, 0)
    src_size, source, executable_size, executable = struct.unpack_from('<Q32sQ32s', body, 56)
    assert src_size == executable_size == 32 and executable.hex() == program
    return body


old = verified(original, archived_executable)
assert hashlib.sha256(old).hexdigest() == checkpoint_pin
new = verified(fresh, binary_pin.read_text().split()[0])
# Payload following the two provenance strings, including its derived-state witness,
# is byte-identical to the pinned endpoint. The solver checks that witness on ingest.
rebound = old[:56] + new[56:136] + old[136:-32]
with destination.open('xb') as stream:
    stream.write(rebound)
    stream.write(hashlib.sha256(rebound).digest())
