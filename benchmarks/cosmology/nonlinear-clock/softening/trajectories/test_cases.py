"""Independent lightweight preflight for the six shared-clock cases."""
import math
import unittest
import run_case as r


class CaseTests(unittest.TestCase):
    def test_clock_matrix(self):
        self.assertEqual(len(r.CASES), 6)
        for key, (eps, cap, count) in r.CASES.items():
            self.assertEqual(count, math.ceil(math.log(1.0048)/float(cap)))
            self.assertEqual(key, f"eps{round(1000*float(eps)):03}-s{count}")
            self.assertEqual(r.arguments(key), ["./solver", "--threads", "8", "--gaussian-split-tsc",
                             eps, "initial.csv", "100", "512", "0.308", "100", "43.0187083681447",
                             "1", cap, "epochs", "native"])

    def test_epoch_and_configuration(self):
        config = ("model=flat-lambda-cdm-gaussian-split-tsc-v1\nsoftening_comoving=0.01\n"
                  "box_length=100\nmesh_side=512\nparticles=262144\nomega_m=0.308\n"
                  "hubble_today=100\ng=43.0187083681447\nmax_log_step=0.000078125\n")
        rows = ("snapshot,scale_factor,redshift,step\n0,1.0,0,0\n"
                "1,1.0048,-4.77707006369421094e-3,62\n")
        r.verify("eps010-s62", config, rows)
        for key in ("eps010-s123", "eps020-s62", "eps005-s62"):
            with self.assertRaises(ValueError):
                r.verify(key, config, rows)
        for body in (config+"box_length=100\n",config.replace("512", "256"),
                     config.replace("0.01", "nan"), config.replace("tsc", "cic")):
            with self.assertRaises(ValueError):
                r.verify("eps010-s62", body, rows)
        for data in (rows+"\n", rows.replace("62\n", "61\n"), rows.replace("1.0048", "1.0049"),
                     rows.replace("-4.777", "-4.770"), rows.replace("redshift", "x")):
            with self.assertRaises(ValueError):
                r.verify("eps010-s62", config, data)


if __name__ == "__main__":
    unittest.main()
