"""Lossless transport for these ordered, equal-mass, 1-based cosmology-box archives."""
from hashlib import sha256
import struct

COLUMNS = b"id,mass,x,y,z,vx,vy,vz,qx,qy,qz\n"
SIZE = 64**3
ITEM = struct.Struct("<6d")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(blob):
    return sha256(blob).hexdigest()


def compact(data):
    header, *rows = data.splitlines(keepends=True)
    require(header == COLUMNS and len(rows) == SIZE, "particle inventory")
    mass = rows[0].split(b",")[1]
    result = bytearray(struct.pack("<d", float(mass)))
    for i, row in enumerate(rows, 1):
        key, m, x, y, z, _, _, _, qx, qy, qz = row.split(b",")
        require(int(key) == i and m == mass, "expected contiguous IDs and equal masses")
        result.extend(ITEM.pack(*map(float, (x, y, z, qx, qy, qz))))
    return result


def rust(x):
    digits, exponent = f"{x:.17e}".split("e")
    return f"{digits}e{int(exponent)}"


def restore(data, scale):
    require(len(data) == 8 + SIZE * ITEM.size, "transport size")
    mass = rust(struct.unpack_from("<d", data)[0])
    result = bytearray(COLUMNS)
    for i, values in enumerate(ITEM.iter_unpack(memoryview(data)[8:]), 1):
        x, y, z, qx, qy, qz = values
        row = x, y, z, qx / scale, qy / scale, qz / scale, qx, qy, qz
        result.extend((f"{i},{mass}," + ",".join(map(rust, row)) + "\n").encode())
    return result
