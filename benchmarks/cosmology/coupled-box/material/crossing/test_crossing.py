"""Synthetic controls for stream receipts, exact replay and signed reductions."""
import gzip
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import crossing as c


BINARY = "a"*64
INITIAL = b"INITIAL 0 seed\nSTATE 0 totals\nGAS 0 load\nDM 0 force\n"


def native(end, tag="STREAM_V1"):
    """Framing fixture only. Numerical field checks belong to stream.read."""
    data = f"{tag} 16 192 {end} eps gamma k0\n".encode()+INITIAL
    data += b"".join(f"STEP {j} time\nLOAD 0 gravity\nSTATE {j} totals\n".encode()
                     for j in range(1, end+1))
    return data+f"END {end}\n".encode()


def gas(n, shift=0.):
    x = [i/n+(shift if i == n//16 else 0.) for i in range(n)]
    return [SimpleNamespace(x=u, h=v-u, m=c.m.GAS/n) for u, v in zip(x, x[1:]+[1.])]


class Crossing(unittest.TestCase):
    def test_receipt(self):
        raw = native(98)
        packed = gzip.compress(raw[:-1], mtime=0)
        job = dict(args=["timeout", "1800", "./solver", "stream", "16", "192", "98"],
                   return_code=0, cpu=1, threads=1, memory="2Gi", compression="gzip",
                   inputs={"solver": BINARY}, resources=["x86_64", "1", "max 100000", "2147483648"],
                   archived_sha256=sha256(packed).hexdigest(), output_sha256=sha256(raw).hexdigest(),
                   trailing_lfs_removed=1)
        self.assertEqual(c.packet(packed, job, BINARY, 16, 192, 98), raw)
        for change in (dict(return_code=1), dict(inputs={"solver": "f"*64}), dict(threads=2),
                       dict(args=job["args"][:-1]+["128"]), dict(trailing_lfs_removed=0),
                       dict(resources=["x86_64", "1", "max 100000", "1073741824"]),
                       dict(output_sha256="b"*64), dict(archived_sha256="b"*64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                c.packet(packed, {**job, **change}, BINARY, 16, 192, 98)

    def test_inventory(self):
        jobs = {"control": dict(args=["python3", "-B", "test_stream.py"])}
        meta = dict(binaries={"sheet-force": BINARY}, revision="b"*40, profile="release",
                    lto="off", codegen_units=16, runs=jobs)
        files = set()
        for end in c.ENDS:
            for n in c.m.SIDES:
                for clock in c.CLOCKS:
                    name = c.key(n, clock, end)
                    jobs[name] = dict(args=["timeout", "1800", "./solver", "stream",
                                            str(n), str(clock), str(end)])
                    files.add(name+".txt.gz")
            self.assertEqual(c.inventory(meta, files, 98), BINARY)
            self.assertEqual(c.inventory(meta, files, end), BINARY)
            with self.assertRaises(ValueError):
                c.inventory(meta, files-{name+".txt.gz"}, 98)
            if end < 192:
                with self.assertRaises(ValueError):
                    c.inventory(meta, files, 192)
        jobs["duplicate"] = jobs[name]
        with self.assertRaises(ValueError):
            c.inventory(meta, files, 98)
        del jobs["duplicate"], jobs[name]
        with self.assertRaises(ValueError):
            c.inventory(meta, files-{name+".txt.gz"}, 98)
        with self.assertRaises(ValueError):
            c.unique([("runs", {}), ("runs", {})])

    def test_opening(self):
        old, fresh = native(98, "MATERIAL_V1"), native(128)
        # The dissipative step may change immediately after the common initial state.
        changed = fresh.replace(b"STEP 1 time", b"STEP 1 changed")
        self.assertEqual(c.opening(old, changed, 16, 192, 128), sha256(INITIAL).hexdigest())
        for marker in (b"eps", b"seed", b"GAS 0 load", b"DM 0 force", b"STEP 1 "):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                c.opening(old, fresh.replace(marker, b"altered", 1), 16, 192, 128)

    def test_prefix(self):
        short, long = native(98), native(192)
        body = short.split(b"\n", 1)[1][:-len(b"END 98\n")]
        self.assertEqual(c.prefix(short, long, 16, 192, 98, 192), sha256(body).hexdigest())
        for marker in (b"gamma", b"gravity", b"STATE 98 totals", b"STEP 99 ", b"END 192"):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                c.prefix(short, long.replace(marker, b"altered", 1), 16, 192, 98, 192)

    def test_crossing_support(self):
        a = dict(final=dict(a=.5), support16=c.precursor.support(gas(16)))
        b = dict(final=dict(a=.5), support16=c.precursor.support(gas(32, 1/128)))
        delta = c.precursor.difference(a, b)
        self.assertEqual(delta["width"], [1/128, -1/128]+[0.]*14)
        self.assertLess(delta["density"][0], 0.)
        self.assertGreater(delta["density"][1], 0.)
        self.assertEqual(delta["density_peak_i"], 1)
        with self.assertRaises(ValueError):
            c.precursor.difference(a, dict(b, final=dict(a=.51)))

    def test_reduction(self):
        last = SimpleNamespace(a=c.m.A0*2.5**(98/192), gas=gas(16))
        states = [last]*99
        balance = dict(n=16, clock=192, end=98, steps=98, boundaries=99, passed=True)
        diagnostic = dict(reversal_a=None, screen=dict(track=[], simultaneous_steps=[]))
        with patch.object(c.stream, "read", return_value=(balance, states)), \
                patch.object(c.profiles, "measure", return_value=diagnostic) as measure:
            report, endpoint = c.case(b"fixture", 16, 192, 98)
            self.assertEqual(report["profiles"], diagnostic)
            self.assertEqual(endpoint["support16"]["width"], [1/16]*16)
            measure.assert_called_once_with(states, 16, 192, 98)
            balance["passed"] = False
            with self.assertRaises(ValueError):
                c.case(b"fixture", 16, 192, 98)
            self.assertEqual(measure.call_count, 1)


if __name__ == "__main__":
    unittest.main()
