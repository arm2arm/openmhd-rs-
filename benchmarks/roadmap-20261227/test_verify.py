"""Controls for the roadmap archive reader. Only small in-memory inputs are needed."""
import unittest

from verify import campaign, single_test


class Evidence(unittest.TestCase):
    def test_exact_rust(self):
        args = ['./solver', 'tests::flux', '--exact', '--nocapture']
        out = (b'\nrunning 1 test\ntest tests::flux ... diagnostic\nok\n'
               b'test result: ok. 1 passed; 0 failed; 0 ignored; 4 filtered out\n')
        self.assertEqual(single_test(args, out, 'flux'), 'rust')
        for bad in (out.replace(b'1 test', b'0 tests'), out.replace(b'flux', b'other'),
                    out.replace(b'1 passed', b'0 passed'), out+out):
            with self.assertRaises(ValueError):
                single_test(args, bad, 'flux')

    def test_exact_python(self):
        args = ['python3', '-B', 'test.py', 'Case.test_flux', '-v']
        out = b'test_flux (__main__.Case) ... ok\nRan 1 test in 0.001s\n\nOK\n'
        self.assertEqual(single_test(args, out, 'flux'), 'python')
        for bad in (out.replace(b'1 test', b'2 tests'), out.replace(b'flux', b'other'),
                    out.replace(b'OK', b'OK (skipped=1)'), out+out):
            with self.assertRaises(ValueError):
                single_test(args, bad, 'flux')

    def test_campaign(self):
        expected = {'t': (1, 'rust-tests'), 'p': (1, 'Case'), 'r': (1, None)}
        rust = dict(group='t', args=['./solver', 'tests::flux', '--exact', '--nocapture'],
                    inputs={'solver': 'a'*64})
        py = dict(group='p', args=['python3', '-B', 'test.py', 'Case.test_read', '-v'],
                  inputs={'test.py': 'b'*64})
        runs = dict(flux=rust, read=py, model=dict(group='r'))
        data = dict(binaries={'rust-tests': 'a'*64}, runs=runs)
        campaign(data, expected)
        for bad in (dict(flux=rust, read=py), dict(runs, extra=rust),
                    dict(runs, flux=dict(rust, inputs={'solver': 'b'*64})),
                    dict(runs, read=dict(py, args=py['args'][:-2]+['Other.test_read', '-v']))):
            with self.assertRaises(ValueError):
                campaign(dict(data, runs=bad), expected)


if __name__ == '__main__':
    unittest.main()
