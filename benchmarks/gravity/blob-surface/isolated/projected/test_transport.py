from types import SimpleNamespace
import unittest

from check_surface import face_inventory
from transport import decompose


class Transport(unittest.TestCase):
    def setUp(self):
        self.grid = SimpleNamespace(n=4, dt=.25, faces=list(face_inventory(4)))
        self.faces = {key[:2]: ((0.,), 0., 0.) for key in self.grid.faces}
        self.psi = [(i % 4)/4 for i in range(64)]
        self.state = [((1., 0., 0.), (-1., 0., 0.))]*64

    def test_uniform_gradient(self):
        row = decompose(self.grid, self.state, self.state, self.psi, self.faces)
        self.assertEqual(row["outer"], -16.)
        self.assertEqual(row["deficit"], row["outer"])
        self.assertEqual(row["centered"], 0.)
        self.assertEqual(row["interior"], 0.)

    def test_seam_sign(self):
        self.faces[0, 3] = ((2.,), 2., 0.)
        state = [((0., 0., 0.), (0., 0., 0.))]*64
        state[0] = self.state[0]
        row = decompose(self.grid, state, state, self.psi, self.faces)
        self.assertEqual(row["centered"], .25)
        self.assertEqual(row["face"], -1.5)
        self.assertEqual(row["transfer"], 1.75)
        self.assertEqual(row["outer"], -.5)
        self.assertEqual(row["deficit"], 1.25)

    def test_covariance(self):
        end = [((-1., 0., 0.), (1., 0., 0.))]*64
        row = decompose(self.grid, self.state, end, self.psi, self.faces)
        self.assertEqual(row["time"], -16.)
        self.assertEqual(row["time"], row["deficit"])

    def test_incomplete_exchange(self):
        self.faces.pop((0, 1))
        with self.assertRaises(ValueError):
            decompose(self.grid, self.state, self.state, self.psi, self.faces)


if __name__ == "__main__":
    unittest.main()
