"""Standard-library controls for full-period bookkeeping and comparison."""

import io
import unittest

import full as f


def history(fine):
    frames, denominator, shift = (f.FRAMES, 2048, 0.125) if fine else (range(0, 1025, 64), 1024, 0.)
    return [dict(step=j, time=j/denominator, energy_over_initial=1-j/denominator+shift,
                 mean_abs_axial_over_initial_rms=j/denominator-shift, budget=0., mean_over_scale=0.,
                 divergence_rms=[shift]*3, conserved=[shift]*5) for j in frames]


class Full(unittest.TestCase):
    def test_rust_diagnostics(self):
        method = "moving3::projection::strips::rectangular_strip_restart_and_screen_scale"
        log = (f"\nrunning 1 test\ntest {method} ... STRIP 16 4 1 2 3 4 5 6\n"
               "SCREEN 16 4 4 1 2 3 4 5\nok\n\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured\n")
        self.assertTrue(f.successful_rust_test(log, method))
        for bad in (log.replace("STRIP", "OTHER"), log.replace(" 6\n", " inf\n"),
                    log.replace("SCREEN", "STRIP"), log.replace("\nok\n", "\nFAILED\n"),
                    log.replace("1 passed", "0 passed"), log.replace(method, "wrong")):
            self.assertFalse(f.successful_rust_test(bad, method))
        simple = log.replace(method, "ordinary").replace(
            "STRIP 16 4 1 2 3 4 5 6\nSCREEN 16 4 4 1 2 3 4 5\n", "")
        self.assertTrue(f.successful_rust_test(simple, "ordinary"))
        self.assertFalse(f.successful_rust_test(log.replace(method, "ordinary"), "ordinary"))

    def test_prefix(self):
        body = "FRAME 128 0.06250\nC 0 1.0\n"
        tail = "S 129 0 1 1 0 0 0\n"
        stream = io.StringIO(body + tail)
        reader = f.Prefix(stream, io.StringIO(body + "END 128\n"))
        self.assertEqual(reader.readline() + reader.readline(), body)
        self.assertEqual(reader.finish()["bytes"], len(body))
        self.assertEqual(stream.read(), tail)
        for change in (body.replace("1.0", "1.00"), body.replace("C ", "C  "), body[:-1]):
            reader = f.Prefix(io.StringIO(change), io.StringIO(body))
            reader.readline()
            with self.assertRaises(ValueError):
                reader.readline()
        reader = f.Prefix(io.StringIO(body), io.StringIO(body+"END 128\nextra\n"))
        reader.readline()
        reader.readline()
        with self.assertRaises(ValueError):
            reader.finish()

    def test_prefix_measurements(self):
        identity = dict(output_sha256="a"*64, archived_sha256="b"*64, name="job")
        report = dict(stages={"count": 256}, history=history(True)[:3], failed=[])
        old = dict(report, output_sha256="a"*64, archived_sha256="b"*64, workflow="job")
        f.prefix_result(report, old, identity)
        for change in (dict(stages={"count": 257}), dict(history=report["history"][:-1]),
                       dict(archived_sha256="different"), dict(workflow="other")):
            with self.assertRaises(ValueError):
                f.prefix_result(report, dict(old, **change), identity)

    def test_cadence(self):
        frames = history(True)
        self.assertEqual(list(f.samples(frames)), [0., 1/32, 1/16, 1/4, 1/2, 3/4, 1.])
        for change in (frames[:-1], frames[1:], frames[:1]+frames, frames[::-1],
                       [dict(frames[0], time=1e-14), *frames[1:]]):
            with self.assertRaises(ValueError):
                f.samples(change)

    def test_common_times(self):
        fine, coarse = (dict(history=history(grid), initial_mean_b2=1., initial_energy_over_continuum=1.,
                             translated_initial_vector_l1_over_scale=float(grid)) for grid in (True, False))
        result = f.resolution(fine, coarse)
        self.assertEqual(result["translated_initial_vector_l1_over_scale"], 1.)
        self.assertEqual([v["time"] for v in result["history"]], [0., *f.TIMES])
        for row in result["history"]:
            self.assertEqual(row["step32"], 2*row["step16"])
            self.assertEqual(row["energy_over_initial"], 0.125)
            self.assertEqual(row["mean_abs_axial_over_initial_rms"], -0.125)
            self.assertEqual(row["divergence_rms"], [0.125]*3)
        coarse["history"].pop(2)
        with self.assertRaises(ValueError):
            f.resolution(fine, coarse)

    def test_strokes(self):
        header = "panel,mesh,N,t,estimate,lower_stroke,upper_stroke\n"
        rows = [f"{panel},fixed,32,{time},0.5,0.375,0.625\n" for panel in f.PANELS for time in f.TIMES]
        data = header + "".join(rows)
        report = f.paper(history(True), data + "B2,fixed,16,0.125,1.,1.,1.\n")
        self.assertEqual(len(report["B2"]), 5)
        self.assertEqual(report["B2"][2]["measured_minus_estimate"], 0.125)
        self.assertEqual(report["Bz"][2]["measured_minus_estimate"], -0.125)
        self.assertTrue(report["B2"][2]["inside_stroke"])
        self.assertTrue(report["Bz"][2]["inside_stroke"])
        self.assertFalse(report["B2"][4]["inside_stroke"])
        for bad in (data+rows[1], header+"".join(rows[:-1]), data.replace("0.625", "0.499"),
                    data.replace("0.625", "inf"), data.replace("B2,fixed", "B2,comoving")):
            with self.assertRaises(ValueError):
                f.paper(history(True), bad)

    def test_receipt(self):
        binary = "a"*64
        args = ["timeout", "28800", "./solver", "rectangular-crossing", "fixed", "32", "4"]
        row = dict(args=args, inputs={"solver": binary}, group="fct27f", name="om26-fct27f-fixed-32.1",
                   cpu=4, threads=4, memory="12Gi", resources=["x86_64", "1", "max 100000", "12884901888"],
                   return_code=0, command_sha256="b"*64, image_sha256="c"*64)
        f.receipt("fixed", row, binary)
        for change in (dict(args=args[:-1]), dict(inputs={}), dict(cpu=1), dict(group="rct27b"),
                       dict(memory="8Gi"), dict(name="om26-fct27f-boost-32.1"), dict(return_code=1)):
            with self.assertRaises(ValueError):
                f.receipt("fixed", dict(row, **change), binary)

    def test_scoped_status(self):
        cases = {motion+"-32": dict(failed=[]) for motion in f.MOTIONS}
        single = {"fixed-32": cases["fixed-32"]}
        result = f.outcome(single, "fixed", None)
        self.assertTrue(result["case_passed"])
        self.assertFalse(result["complete"])
        self.assertIsNone(result["passed"])
        limit = dict(magnetic_l1_over_scale=1e-3)
        self.assertTrue(f.outcome(cases, None, limit)["passed"])
        self.assertFalse(f.outcome(cases, None, dict(magnetic_l1_over_scale=0.00101))["passed"])
        cases["fixed-32"]["failed"].append("budget")
        self.assertFalse(f.outcome(cases, None, limit)["passed"])
        self.assertFalse(f.outcome(single, "fixed", None)["case_passed"])
        with self.assertRaises(ValueError):
            f.outcome(single, None, limit)


if __name__ == "__main__":
    unittest.main()
