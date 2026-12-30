"""Small adversarial controls for the continuing face intervention."""
import unittest
from history import METRICS, response, validate_frame, verify_update


class History(unittest.TestCase):
    def test_identity(self):
        gas = dict(digest="drift")
        initial = dict(digest="a")
        ref = dict(step=22, sha256="x", conservation=0., fields=dict(drift=gas, local=initial))
        sample = dict(ref, fields=dict(drift=gas, carried=initial))
        validate_frame(sample, ref, True)
        with self.assertRaisesRegex(ValueError, "starting frame"):
            validate_frame(dict(sample, sha256="y"), ref, True)
        with self.assertRaisesRegex(ValueError, "reference gas"):
            validate_frame(dict(sample, conservation=1e-14), ref, False)
        final = dict(digest="b", axial=.5, energy=.25, mean_over_scale=0.)
        rule = dict(native=dict(final="b"), emf=dict(final=final))
        data = dict(field_digest="a", rules=dict(partial=rule))
        verify_update(data, initial, final, "partial")
        with self.assertRaisesRegex(ValueError, "broken trajectory"):
            verify_update(data, final, final, "partial")

    def test_signs(self):
        start = dict.fromkeys(METRICS, -2.)
        end = dict.fromkeys(METRICS, -1.)
        changes = {k: dict(face=1., projection=-.5, screen=.5, net=1.,
                            native_minus_common=0., native_net=1.) for k in METRICS}
        self.assertEqual(response(start, end, changes),
                         dict(positive_change=True, positive_endpoint=False))
        with self.assertRaisesRegex(ValueError, "closure"):
            response(start, dict(end, translation=0.), changes)
