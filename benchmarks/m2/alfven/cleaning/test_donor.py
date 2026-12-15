"""Analytic periodic controls of the surface moments and the affine face fit."""
from fractions import Fraction as F
import struct
import unittest

import numpy as np

from advective import error
from certified_fans import certified_fans, encoded_coordinate, encodings, triangle_areas
from donor import limiter, motion, rate


def grid():
    n = 4
    h = 1./n
    coords = np.indices((n, n, n)).reshape(3, -1).T
    positions = (coords+.5)*h
    ids = np.arange(n**3).reshape((n, n, n))
    left, right, images, vertices = [], [], [], []
    for i, index in enumerate(coords):
        for k in range(3):
            peer = index.copy()
            peer[k] += 1
            left.append(i)
            right.append(ids[tuple(peer % n)])
            images.append(peer // n)
            for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                vertices.append(np.roll(np.array([1., x, y])*.5*h, k))
    return (positions, np.zeros_like(positions), np.full(n**3, h**3),
            np.zeros_like(positions), np.array([10., 7., -3.]),
            np.asarray(left), np.asarray(right), np.asarray(images),
            np.full(len(left), 4), np.asarray(vertices))


class DonorTests(unittest.TestCase):
    def test_exact_centroid_moment_with_periodic_images(self):
        args = grid()
        inputs = args[3]
        inputs[:, 0] = np.sin(2*np.pi*args[0][:, 0])
        inputs[:, 1:] = [-.125, .375]
        faces = motion(*args)
        expected = inputs.copy()
        expected[:, 0] *= .5
        error(faces.velocity-args[4]-expected, "moving centroids")
        self.assertTrue(faces.resolved.all())
        self.assertEqual(len(faces.peer), 6*len(inputs))

    def test_linear_face_fit_and_upwind_reversal(self):
        args = grid()
        faces = motion(*args)
        values = np.zeros_like(args[0])
        values[:, 0] = np.sin(2*np.pi*args[0][:, 0])
        velocity = np.zeros_like(values)
        velocity[:, 0] = 1.
        g = np.zeros((len(values), 3, 3))
        limited = limiter(faces, values, g)
        forward = 4.*(np.roll(values, -16, axis=0)-values)
        backward = 4.*(values-np.roll(values, 16, axis=0))
        error(rate(faces, values, limited, velocity)-forward, "upwind")
        error(rate(faces, values, limited, velocity, True)-backward, "downwind")
        self.assertGreater(float(np.max(abs(forward-backward))), 1.)

    def test_exact_fan_retains_sub_ulp_edges(self):
        h, d = F(1, 16), F(1, 2**70)
        face = [(h, h+x*d, h+y*d) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        width = 2**70
        planes = [dict(n=tuple(sign if i == axis else 0 for i in range(3)), h=int(sign*value*width))
                  for axis in range(3) for sign, value in ((-1, h), (1, h+d))]
        rounded = np.asarray(face, dtype=float)
        self.assertEqual(len(np.unique(rounded, axis=0)), 1)
        self.assertEqual(sum(triangle_areas(face, rounded, planes, width)), float(d*d))
        with self.assertRaisesRegex(ValueError, "degenerate"):
            triangle_areas([face[0]]*4, rounded, planes, width)
        with self.assertRaisesRegex(ValueError, "differs"):
            triangle_areas(face, np.nextafter(rounded, 1.), planes, width)

    def test_unreduced_writer_and_extra_support(self):
        scale = 2**57
        v = F(2**53+3, scale)
        self.assertNotEqual(float(v), encoded_coordinate(v, scale))
        self.assertEqual(encoded_coordinate(-v, scale), -(2**53+2)/scale)
        with self.assertRaisesRegex(ValueError, "scale"):
            encoded_coordinate(v, 1)
        planes = [dict(n=tuple(int(i == k) for i in range(3)), h=v.numerator) for k in range(3)]
        planes.append(dict(n=(3, 0, 0), h=3*v.numerator))
        possible = encodings((v, v, v), planes, scale)
        self.assertEqual(possible, {struct.pack(">3d", *([encoded_coordinate(v, k*scale)]*3))
                                    for k in (1, 3)})

    def test_cover_identifies_periodic_peer_and_vertex_cycle(self):
        coords = np.indices((8, 8, 8)).reshape(3, -1).T
        positions = (coords+.5)/8
        side = np.array([[-1, -1, 1], [-1, 1, 1], [-1, 1, -1], [-1, -1, -1]])/16.
        args = (positions, np.zeros_like(coords), [0], [448], [[-1, 0, 0]], np.array([4]))
        [(span, weights)] = certified_fans(*args, side, [0])
        self.assertEqual(span, slice(0, 4))
        self.assertEqual(sum(weights), 1./64)
        with self.assertRaisesRegex(ValueError, "differs"):
            list(certified_fans(*args, side[::-1], [0]))
        with self.assertRaisesRegex(ValueError, "absent exact face"):
            list(certified_fans(*args[:-2], [[0, 0, 0]], args[-1], side, [0]))

    def test_reject_collapsed_faces_and_invalid_volume(self):
        args = grid()
        args[-1][:4] = 0.
        with self.assertRaisesRegex(ValueError, "polygon"):
            motion(*args)
        args = grid()
        args[2][0] = 0.
        with self.assertRaisesRegex(ValueError, "volumes"):
            motion(*args)


if __name__ == "__main__":
    unittest.main()
