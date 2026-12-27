"""Integrity checks for the solver-only comparison."""
import gzip
from hashlib import sha256
import unittest

import relaxed as r


def record(clock, end):
    return f"STREAM_V1 64 {clock} {clock*end//192} control\nbody\nEND {clock*end//192}\n".encode()


class Relaxed(unittest.TestCase):
    def test_paired_release(self):
        for end in (128, 192):
            names = [r.key(c, e) for e in r.ENDS if e <= end for c in r.c.CLOCKS]
            jobs = {k: dict(args=[]) for k in names}
            meta = dict(binaries={"sheet-force": "f"*64}, revision="a"*40, profile="release",
                        codegen_units=16, lto="off", runs=jobs)
            files = [k+".txt.gz" for k in names]
            self.assertEqual(r.inventory(meta, files, 128), "f"*64)
            self.assertEqual(r.inventory(meta, files, end), "f"*64)
            with self.assertRaises(ValueError):
                r.inventory(meta, files[1:], end)
            del jobs[names[0]]
            with self.assertRaises(ValueError):
                r.inventory(meta, files[1:], end)

    def test_relaxed_command(self):
        raw = record(192, 192)
        packed = gzip.compress(raw)
        binary = "b"*64
        job = dict(inputs={"solver": binary}, args=["timeout", "1800", "./solver", "relaxed", "64", "192", "192"],
                   return_code=0, compression="gzip", memory="2Gi", cpu=1, threads=1,
                   resources=["x86_64", "1", "max 100000", "2147483648"], trailing_lfs_removed=0,
                   archived_sha256=sha256(packed).hexdigest(), output_sha256=sha256(raw).hexdigest())
        self.assertEqual(r.packet(packed, job, binary, 192, 192), raw)
        for k, v in (("args", [*job["args"][:3], "stream", *job["args"][4:]]), ("return_code", 1),
                     ("output_sha256", "0"*64), ("archived_sha256", "0"*64), ("threads", 2)):
            with self.assertRaises(ValueError):
                r.packet(packed, dict(job, **{k: v}), binary, 192, 192)

    def test_identical_relaxed_prefix(self):
        short = record(384, 128)
        long = record(384, 192).replace(b"END", b"STEP 257 more\nEND")
        self.assertEqual(r.c.prefix(short, long, 64, 384, 128, 192), sha256(b"body\n").hexdigest())
        for data in (long.replace(b"body", b"changed"), long.replace(b"257", b"258")):
            with self.assertRaises(ValueError):
                r.c.prefix(short, data, 64, 384, 128, 192)


if __name__ == "__main__":
    unittest.main()
