"""Synthetic controls for the simultaneous dust and gas centroid comparison."""

import math
import struct
import unittest

import sampling as s


def row(j, gas=1., dust=1., mg=1., md=1.):
    return dict(time=j/10, mass=mg, dust=md, height=gas, dust_height=dust,
                pressure=1., seconds=j)


def layer(start):
    return dict(start=start, end=2*start, pictures=start//2 + 1,
                stokes=1., stopping=0.85, gas_height=2., dust_height=0.5,
                ratio=0.25, cell=0.5)


class Sampling(unittest.TestCase):
    def test_weighted_heights(self):
        result = s.moments([row(0, 1, 2, 1, 3), row(1, 3, 1, 3, 1)])
        self.assertAlmostEqual(result["gas"], math.sqrt(7))
        self.assertAlmostEqual(result["dust"], math.sqrt(13/4))
        self.assertAlmostEqual(result["ratio"], math.sqrt(13/28))
        instant = result["instantaneous_ratio"]
        self.assertAlmostEqual(instant["mean"], 7/6)
        self.assertAlmostEqual(instant["population_std"], 5/6)
        self.assertEqual((instant["minimum"], instant["maximum"]), (1/3, 2))
        with self.assertRaises(ValueError):
            s.moments([])

    def test_picture_times(self):
        rows = [row(j, dust=1 if j % 20 == 0 else 2) for j in range(2001)]
        for start, count, pictures in [(50, 501, 26), (100, 1001, 51)]:
            result = s.window(rows, layer(start))
            self.assertEqual(result["dense"]["count"], count)
            self.assertEqual(result["pictures"]["count"], pictures)
            self.assertEqual(result["pictures"]["times"], [start, 2*start])
            self.assertEqual(result["pictures"]["dust"], 1.)
            self.assertAlmostEqual(result["dense"]["dust"], math.sqrt(4 - 3*pictures/count))
            self.assertEqual(result["first_half"]["times"], [start, 1.5*start])
            self.assertEqual(result["second_half"]["times"], [1.5*start, 2*start])
            for half in ("first_half", "second_half"):
                self.assertEqual(result[half]["count"], (count+1)//2)
        with self.assertRaises(ValueError):
            s.window(rows[:-1], layer(100))

    def test_centroid_contrasts(self):
        rows = [row(j, dust=1 if j <= 1500 else 2) for j in range(2001)]
        result = s.window(rows, layer(100))
        self.assertTrue(result["unresolved_upper_limit"])
        self.assertAlmostEqual(result["second_minus_first"]["dust"], math.sqrt(2001/501) - 1)
        self.assertEqual(result["endpoint_minus_layer"], dict(gas=-1., dust=1.5, ratio=1.75))
        self.assertGreater(result["endpoint_minus_dense"]["dust"], 0)
        self.assertGreater(result["dense_minus_pictures"]["ratio"], 0)
        for key in s.METRICS:
            parts = [result[k][key] for k in ("endpoint_minus_dense", "dense_minus_pictures",
                                               "pictures_minus_layer")]
            self.assertAlmostEqual(math.fsum(parts), result["endpoint_minus_layer"][key])

    def test_restart_times(self):
        rows = [row(j) for j in range(11)]
        duplicate = dict(rows[5], seconds=0)
        self.assertEqual(s.history(rows[:6]+[duplicate]+rows[6:], 1), s.history(rows, 1))
        for bad in (rows[:6]+[dict(duplicate, dust_height=3)]+rows[6:],
                    rows[:3]+rows[4:], rows[:-1], rows[:-1]+[row(10, mg=0)],
                    rows[:-1]+[row(10, dust=math.nan)]):
            with self.assertRaises(ValueError):
                s.history(bad, 1)

    def test_map_moments(self):
        profile = [0.]*29 + [10., 10.] + [0.]*29
        result = s.endpoint_map(profile, row(2000, md=2., dust=0.2))
        hd = 0.05 + 0.1*(1 - math.exp(-0.5))
        self.assertAlmostEqual(result["map_rms"], 0.05)
        self.assertAlmostEqual(result["map_rms_minus_centroid"], -0.15)
        self.assertAlmostEqual(result["Hd"], hd)
        self.assertAlmostEqual(result["Hd_over_centroid_rms"], hd / 0.2)
        for missing in ([1.]*60, [1.]*29+[0., 0.]+[1.]*29, [1.]*31 + [0.]*29):
            record = s.endpoint_map(missing, row(2000, md=sum(missing)*0.1))
            self.assertIsNone(record["Hd"])
            self.assertIsNone(record["Hd_over_map_rms"])
        with self.assertRaises(ValueError):
            s.endpoint_map(profile, row(2000, md=1.))
        with self.assertRaises(ValueError):
            s.endpoint_map(profile, row(1999, md=2.))

    def test_map_contract(self):
        def array(shape, payload):
            header = repr(dict(descr="<f8", shape=shape, fortran_order=False)).encode("ascii")
            header = header.ljust(117) + b"\n"
            return b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header + payload

        body = struct.pack("<200d", *range(200)) + struct.pack("<d", 3.)*(200*59)
        data = array((60, 200), body)
        self.assertEqual(s.map_density(data), [99.5] + [3.]*59)
        for bad in (data[:-1], array((200, 60), body), data[:-8]+struct.pack("<d", -1.),
                    data[:-8]+struct.pack("<d", math.nan)):
            with self.assertRaises(ValueError):
                s.map_density(bad)


if __name__ == "__main__":
    unittest.main()
