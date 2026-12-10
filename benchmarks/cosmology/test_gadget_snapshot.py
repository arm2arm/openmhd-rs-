import csv
import hashlib
import io
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import h5py
import numpy as np

from gadget_snapshot import import_snapshot


COMMIT = "c64a4a2dd3c95fc97f3c1efb4b7287599ea9ea4b"
GRAVITY = 3.0 * 0.3 / (8.0 * math.pi)


def shard(path, identities, *, files=1, variable=None):
    n = len(identities)
    with h5py.File(path, "w") as output:
        header = output.create_group("Header").attrs
        header["Time"] = 0.25
        header["Redshift"] = 3.0
        header["BoxSize"] = 1.0
        header["NumFilesPerSnapshot"] = files
        header["NumPart_ThisFile"] = np.array([0, n, 0], dtype=np.uint32)
        header["NumPart_Total"] = np.array([0, 2, 0], dtype=np.uint64)
        header["MassTable"] = [0.0, 0.5 if variable is None else 0.0, 0.0]
        header["Git_commit"] = np.bytes_(COMMIT)
        params = output.create_group("Parameters").attrs
        params["ComovingIntegrationOn"] = 1
        params["BoxSize"] = 1.0
        params["Hubble"] = 1.0
        params["Omega0"] = 0.3
        params["OmegaLambda"] = 0.7
        params["HubbleParam"] = 0.678
        params["GravityConstantInternal"] = GRAVITY
        params["UnitLength_in_cm"] = 1.0
        params["UnitMass_in_g"] = 1.0
        params["UnitVelocity_in_cm_per_s"] = 1.0
        output.create_group("Config").attrs["PERIODIC"] = ""
        particles = output.create_group("PartType1")
        particles["ParticleIDs"] = np.array(identities, dtype=">u8")
        particles["Coordinates"] = np.array([[1.0, 0.125, 0.25], [0.375, 0.5, 0.625]][:n], dtype=">f4")
        particles["Velocities"] = np.array([[4.0, -6.0, 0.25], [-2.0, 8.0, -1.0]][:n], dtype=np.float64)
        if variable is not None:
            particles["Masses"] = np.array(variable, dtype=np.float32)
    return path


def convert(*paths, commit=COMMIT, a=0.25):
    return import_snapshot(paths, commit=commit, expected_count=2, expected_scale_factor=a)


class GadgetSnapshotTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_native_snapshot_velocity_units_and_64_bit_ids(self):
        big = 2 ** 63 + 13
        path = shard(self.root / "snapshot.hdf5", [big, 3])
        data, receipt = convert(path)
        rows = list(csv.reader(io.StringIO(data.decode())))
        self.assertEqual(rows[0], ["id", "mass", "x", "y", "z", "vx", "vy", "vz"])
        self.assertEqual([int(row[0]) for row in rows[1:]], [3, big])
        self.assertEqual([float(word) for word in rows[1][1:]], [0.5, 0.375, 0.5, 0.625, -1., 4., -0.5])
        self.assertEqual([float(word) for word in rows[2][1:]], [0.5, 0., 0.125, 0.25, 2., -3., 0.125])
        self.assertEqual(receipt["header"]["hubble_today"], 1.0)
        self.assertEqual(receipt["observed_mass"], 1.0)
        self.assertEqual(receipt["output"]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(receipt["source_shards"][path.name]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_variable_masses_and_shard_order_are_reproducible(self):
        a = shard(self.root / "snap.0.hdf5", [8], files=2, variable=[0.375])
        b = shard(self.root / "snap.1.hdf5", [4], files=2, variable=[0.625])
        output, receipt = convert(a, b)
        self.assertEqual((output, receipt), convert(b, a))
        rows = list(csv.reader(io.StringIO(output.decode())))[1:]
        self.assertEqual([(int(row[0]), float(row[1])) for row in rows], [(4, .625), (8, .375)])
        self.assertEqual([part["particles"] for part in receipt["source_shards"].values()], [1, 1])

    def test_missing_and_duplicate_shards_are_rejected(self):
        a = shard(self.root / "snap.0.hdf5", [8], files=2)
        b = shard(self.root / "snap.1.hdf5", [8], files=2)
        with self.assertRaisesRegex(ValueError, "shard count"):
            convert(a)
        with self.assertRaisesRegex(ValueError, "each snapshot shard exactly once"):
            convert(a, a)
        with self.assertRaisesRegex(ValueError, "duplicate particle ID"):
            convert(a, b)

    def test_wrong_epoch_source_and_background_are_rejected(self):
        path = shard(self.root / "snapshot.hdf5", [4, 8])
        with self.assertRaisesRegex(ValueError, "wrong GADGET-4 snapshot commit"):
            convert(path, commit="0" * 40)
        with self.assertRaisesRegex(ValueError, "unexpected snapshot scale factor"):
            convert(path, a=0.5)
        with h5py.File(path, "r+") as snapshot:
            snapshot["Header"].attrs["MassTable"] = [0., .4, 0.]
        with self.assertRaisesRegex(ValueError, "mass differs from the flat background"):
            convert(path)
        with h5py.File(path, "r+") as snapshot:
            snapshot["Parameters"].attrs["OmegaLambda"] = 0.6
        with self.assertRaisesRegex(ValueError, "flat matter-plus-Lambda"):
            convert(path)

    def test_automatic_internal_gravity_uses_gadget_units(self):
        path = shard(self.root / "snapshot.hdf5", [4, 8])
        expected, _ = convert(path)
        with h5py.File(path, "r+") as snapshot:
            params = snapshot["Parameters"].attrs
            params["GravityConstantInternal"] = 0.0
            params["UnitLength_in_cm"] = 3.0
            params["UnitVelocity_in_cm_per_s"] = 2.0
            params["UnitMass_in_g"] = 12.0 * GRAVITY / 6.6738e-8
        actual, receipt = convert(path)
        self.assertEqual(expected, actual)
        self.assertAlmostEqual(receipt["header"]["gravitational_constant"], GRAVITY, places=16)
        self.assertEqual(receipt["header"]["gravity_parameter"], 0.0)

    def test_external_datasets_cannot_supply_particle_words(self):
        path = shard(self.root / "snapshot.hdf5", [4, 8])
        other = shard(self.root / "other.hdf5", [4, 8])
        with h5py.File(path, "r+") as snapshot:
            group = snapshot["PartType1"]
            del group["Coordinates"]
            group["Coordinates"] = h5py.ExternalLink(other.name, "/PartType1/Coordinates")
        with self.assertRaisesRegex(ValueError, "externally linked HDF5 member Coordinates"):
            convert(path)


if __name__ == "__main__":
    unittest.main()
