"""One independently staged Python control per REANA workflow."""
import unittest

import driver as d


CONFIG = """model=flat-lambda-cdm-treepm-quadrupole-tsc-v1
softening_comoving=0.01
opening_theta=0.3
tree_lanes=1
particles=262144
box_length=100
mesh_side=512
omega_m=0.308
hubble_today=100
g=43.0187083681447
max_log_step=0.000078125"""
HEADER = "snapshot,scale_factor,redshift,step\n"
LATE = HEADER + f"0,1,0,0\n1,1.0048,{1/1.0048-1},62\n"
EARLY = HEADER + "0,0.015625,63,0\n1,0.01566254503602161,62.84658417263243,1\n"


class Opening(unittest.TestCase):
    def test_inventory(self):
        expected = {f"t{theta:03}-s{count}" for theta in (0, 15, 30, 50, 70) for count in (1, 62, 123)}
        self.assertEqual(set(d.CASES), expected | {"direct-s1"})
        self.assertEqual(sum(d.stage(k) == "early" for k in d.CASES), 6)
        for key in expected:
            tag, count = key.split("-s")
            args = d.arguments(key)
            self.assertEqual(args[:5], ["./solver", "--threads", "8", "--treepm-quadrupole", "0.01"])
            self.assertEqual(float(args[5]), int(tag[1:])/100)
            self.assertEqual(args[6:13], ["--tree-lanes", "1", "initial.csv", "100", "512", "0.308", "100"])
            self.assertEqual(args[13:], ["43.0187083681447", "0.015625" if count == "1" else "1",
                                         {"1": "0.0025", "62": "0.000078125", "123": "0.0000390625"}[count],
                                         "epochs", "native"])

    def test_shared_direct(self):
        args = d.arguments("direct-s1")
        self.assertEqual(args[3:5], ["--gaussian-split-tsc", "0.01"])
        self.assertEqual(args[5:], d.arguments("t000-s1")[8:])
        config = CONFIG.replace("treepm-quadrupole", "gaussian-split").replace(
            "opening_theta=0.3\ntree_lanes=1\n", "").replace("0.000078125", "0.0025")
        d.verify("direct-s1", config, EARLY)
        with self.assertRaises(ValueError):
            d.verify("t000-s1", config, EARLY)

    def test_synchronization(self):
        early, late = d.identity("t000-s1"), d.identity("t000-s62")
        self.assertNotEqual(early["initial"], early["synchronized"])
        self.assertEqual(early["synchronized"], d.early.INITIAL)
        self.assertEqual(late["initial"], late["synchronized"])
        self.assertNotEqual(early["synchronized"], late["synchronized"])
        self.assertEqual(early["binary"], late["binary"])

    def test_force(self):
        d.verify("t030-s62", CONFIG, LATE)
        for old, new in (("theta=0.3", "theta=0"), ("lanes=1", "lanes=8"), ("0.01", "0.005"),
                         ("512", "256"), ("quadrupole", "monopole"), ("0.308", "0.3")):
            with self.assertRaises(ValueError):
                d.verify("t030-s62", CONFIG.replace(old, new), LATE)

    def test_clock(self):
        for config, rows in ((CONFIG, EARLY), (CONFIG, LATE.replace(",62", ",61")),
                             (CONFIG, LATE.replace("1.0048", "1.0047")), (CONFIG, LATE + "2,2,-0.5,124\n"),
                             (CONFIG.replace("0.000078125", "0.0000390625"), LATE)):
            with self.assertRaises(ValueError):
                d.verify("t030-s62", config, rows)
        d.verify("t030-s123", CONFIG.replace("0.000078125", "0.0000390625"), LATE.replace(",62", ",123"))

    def test_schema(self):
        for extra in ("tree_lanes=1", "other=1", "empty"):
            with self.assertRaises(ValueError):
                d.verify("t030-s62", CONFIG+"\n"+extra, LATE)
        with self.assertRaises(ValueError):
            d.verify("t030-s62", CONFIG.replace("omega_m", "g"), LATE)

    def test_receipt_identity(self):
        key = "t070-s123"
        row = dict(d.identity(key), files=dict.fromkeys(d.FILES, "1"*64), packet="a"*64)
        self.assertEqual(d.receipt(key, row), row)
        for name, value in d.identity("t015-s1").items():
            if row[name] != value:
                with self.assertRaises(ValueError):
                    d.receipt(key, dict(row, **{name: value}))

    def test_packet(self):
        key = "t015-s62"
        files = dict.fromkeys(d.FILES, "b"*64)
        row = dict(d.identity(key), files=files, packet="0"*64)
        for changes in (dict(files={}), dict(files=dict(files, extra="1"*64)),
                        dict(packet="a"*63), dict(packet="z"*64), dict(binary="0"*64),
                        dict(files=dict.fromkeys(d.FILES, ""))):
            with self.assertRaises(ValueError):
                d.receipt(key, dict(row, **changes))


if __name__ == "__main__":
    unittest.main()
