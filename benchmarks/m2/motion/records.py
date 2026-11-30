"""Canonical little-endian records written by the m2-motion-gcl Rust example."""
import math
import struct
from functools import lru_cache


def require(condition, message):
    if not condition:
        raise ValueError(message)


@lru_cache(maxsize=40)
def layout(pattern):
    return struct.Struct("<" + pattern)


class Reader:
    def __init__(self, body):
        self.body = memoryview(body)
        self.offset = 0

    def fields(self, pattern):
        fmt = layout(pattern)
        values = fmt.unpack_from(self.body, self.offset)
        self.offset += fmt.size
        return values

    def count(self):
        return self.fields("Q")[0]

    def flag(self):
        value, = self.fields("B")
        require(value in (0, 1), "invalid boolean")
        return bool(value)

    def vector(self, size):
        values = self.fields(str(size) + "d")
        require(all(map(math.isfinite, values)), "nonfinite native value")
        return values

    def string(self):
        n = self.count()
        require(0 < n < 128, "invalid record header")
        return self.fields(str(n) + "s")[0].decode("ascii")

    def face(self, count):
        interior = self.flag()
        owner, other = self.fields("2Q")
        require(owner < count, "unknown face owner")
        if interior:
            image = self.fields("3i")
            require(owner < other < count and all(abs(k) <= 1 for k in image),
                    "invalid ordinary periodic face key")
            return (owner, other, image)
        require(other in range(6), "invalid wall patch")
        return (owner, other, ())

    def finish(self):
        require(self.offset == len(self.body), "extra bytes after the last epoch")
