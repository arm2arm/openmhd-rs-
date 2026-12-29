"""Controls for the renamed command and the recorded stop. One method per workflow."""
import gzip
from hashlib import sha256
import json
import unittest

import velocity as v


def native(body, n=64, rate=16):
    raw = body.encode()
    blob = gzip.compress(raw, mtime=0)
    job = dict(args=["timeout", "1800", "./solver", v.VERB, str(n), str(rate)], inputs={"solver": "b"*64},
               return_code=0, cpu=1, threads=1, memory="2Gi", compression="gzip", trailing_lfs_removed=0,
               resources=["x86_64", "1", "max 100000", "2147483648"],
               archived_sha256=sha256(blob).hexdigest(), output_sha256=sha256(raw).hexdigest())
    return blob, job


class Velocity(unittest.TestCase):
    def test_packet(self):
        rest = "FRAME 0\nCELL 0 0 0 0\nEND 1024\n"
        blob, job = native(f"{v.HEADER} 64 16 1024\n"+rest)
        self.assertEqual(v.packet(blob, job, "b"*64, 64, 16), "STRAIN_COLLISION_V1 64 16 1024\n"+rest)
        for change in (dict(args=[*job["args"][:3], "strain-collision", "64", "16"]), dict(return_code=1),
                       dict(threads=2), dict(memory="4Gi"), dict(output_sha256="0"*64),
                       dict(archived_sha256="0"*64), dict(inputs={"solver": "c"*64})):
            self.assertRaises(ValueError, v.packet, blob, dict(job, **change), "b"*64, 64, 16)
        self.assertRaises(ValueError, v.packet, blob, job, "b"*64, 64, 32)

    def test_header(self):
        for head in ("STRAIN_COLLISION_V1 64 16 1024", f"{v.HEADER} 64 16 1025",
                     f"{v.HEADER} 64 32 2048", f"{v.HEADER}2 64 16 1024"):
            blob, job = native(head+"\nEND 1024\n")
            self.assertRaises(ValueError, v.packet, blob, job, "b"*64, 64, 16)

    def test_stop(self):
        def text(count=32, steps=1257, change="5.05e-13"):
            body = "".join(f"STEP {i} 9 0\n" for i in range(1, steps+1))
            trials = "".join(f"TRIAL {i} {change} 148\\n" for i in range(1, count+1))
            return ("STRAIN_COLLISION_V1 256 16 4096\n"+body
                    + f'Error: "collision Picard iteration failed to converge\\n{trials}"\n')
        got = v.stop(text())
        self.assertEqual((got["step"], len(got["trials"]), got["trials"][-1]),
                         (1258, 32, dict(change=5.05e-13, node=148)))
        for bad in (text(count=31), text(change="4e-13"), text().replace("STEP 7 ", "STEP 8 "),
                    text().replace("TRIAL 3 ", "TRIAL 4 "), "STRAIN_COLLISION_V1 256 16 4096\n"):
            self.assertRaises(ValueError, v.stop, bad)

    def test_references(self):
        old = json.loads((v.HERE.parent/"stopped.json").read_text())
        self.assertFalse(old["passed"])
        self.assertEqual(set(old["cases"]), set(v.original.CASES)-{v.STOPPED})
        for case in old["cases"].values():
            self.assertTrue(all(abs(x) < 1e3 for x in v.summary(case).values()))


if __name__ == "__main__":
    unittest.main()
