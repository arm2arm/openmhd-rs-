"""REANA controls for interpreting a single Rust test selected by its exact name."""

import unittest

from m2c_smooth_case import single_test_passed


SELECTOR = "ledger::physical_flux_and_independent_gcl_reconstruct_all_eight_corrected_exchanges"
START = b"running 1 test\n"
NAME = ("test " + SELECTOR + " ... ").encode()
SUMMARY = b"test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 29 filtered out; finished in 0.09s\n"


class RustVerdictTests(unittest.TestCase):
    def test_captured_and_uncaptured_single_test_passes(self):
        self.assertTrue(single_test_passed(START + NAME + b"ok\n\n" + SUMMARY, SELECTOR))
        original = START + NAME + b"GCL max_swept_volume_correction=2.10193877931663329e-10\nok\n\n" + SUMMARY
        self.assertTrue(single_test_passed(original, SELECTOR))

    def test_requires_one_match_for_the_requested_selector(self):
        passing = START + NAME + b"ok\n\n" + SUMMARY
        self.assertFalse(single_test_passed(passing, "ledger::another_case"))
        self.assertFalse(single_test_passed(passing.replace(START, b"running 0 tests\n"), SELECTOR))
        self.assertFalse(single_test_passed(START + NAME + b"diagnostic\n" + NAME + b"ok\n" + SUMMARY, SELECTOR))

    def test_rejects_skips_failures_and_an_earlier_printed_success(self):
        passed = START + NAME + b"ok\n\n" + SUMMARY
        for result in (
            b"test result: ok. 0 passed; 0 failed; 1 ignored; 0 measured; 29 filtered out; finished in 0.00s\n",
            b"test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 29 filtered out; finished in 0.09s\n",
        ):
            self.assertFalse(single_test_passed(passed + result, SELECTOR))
        self.assertFalse(single_test_passed(START + NAME + b"ignored\n" + SUMMARY, SELECTOR))
        self.assertFalse(single_test_passed(START + NAME + b"diagnostic with ok\n" + SUMMARY, SELECTOR))
