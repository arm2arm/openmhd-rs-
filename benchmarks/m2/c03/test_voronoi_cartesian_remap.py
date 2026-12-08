"""Exact geometry, conservation and native-output controls for C03 projection."""

from fractions import Fraction
import gzip
from itertools import product
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from evolution_inputs import sha
from review_evolution import RawLines
from voronoi_cartesian_remap import CellState, c03_origin, laboratory_state, overlaps, project, unpack_snapshot


class VoronoiRemapTests(unittest.TestCase):
    def test_selects_native_c03_cell_words_by_snapshot_tag(self):
        def hex_words(values):
            return b" ".join(struct.pack(">d", value).hex().encode() for value in values)

        owner = f"{303:016x}{0:016x}".encode()
        payload = hex_words((.75, .5, .25, 0., 0., 0., 1., 1., .2, -.3, .4, 2.,
                             0., 0., 0., 0., .5, -.6, .7, 1., 1., 0., 0., 0.))
        record = b"CELL " + owner + b" 1 -1 0 " + payload
        end = b"\nPOLYGON left\nPOLYGON right\nEND_SNAPSHOT 4\n"
        header = b"C03_SNAPSHOT 4 1 1 " + hex_words((.125,))
        cells, time = unpack_snapshot(header + b"\n" + record + end, 1)
        self.assertEqual(time, .125)
        self.assertEqual(cells[owner.decode()], CellState(
            (Fraction(3, 4), Fraction(1, 2), Fraction(1, 4)), (1, -1, 0), 1.,
            (1., .2, -.3, .4, 2.), 1., (.5, -.6, .7)))
        with self.assertRaisesRegex(ValueError, "complete native cell record"):
            unpack_snapshot(header.replace(b"C03_SNAPSHOT", b"SNAPSHOT") + b"\n" + record + end, 1)

    def test_exact_oblique_tetrahedron_and_lifted_periodic_images(self):
        o, x, y, z = (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)
        faces = ((o, y, x), (o, x, z), (o, z, y), (x, y, z))
        expected = {(0, 0, 0): Fraction(5, 48), (1, 0, 0): Fraction(1, 48),
                    (0, 1, 0): Fraction(1, 48), (0, 0, 1): Fraction(1, 48)}
        self.assertEqual(overlaps(faces, 2), expected)
        shifted = tuple(tuple((a - 1, b + 1, c - 2) for a, b, c in face) for face in faces)
        self.assertEqual(overlaps(shifted, 2), expected)

    def test_wrapped_cartesian_mesh_preserves_mass_momentum_energy_and_field_statistics(self):
        original, cells = {}, {}
        for counter, index in enumerate(product(range(2), repeat=3)):
            owner = f"{303:016x}{counter:016x}"
            x, y, z = (Fraction(2 * i + 1, 4) for i in index)
            original[owner] = x, y, z
            lifted = x + Fraction(7, 8)
            winding = lifted.numerator // lifted.denominator
            rho = 2.0 if index[0] == 0 else 6.0
            b = 1.0 if index[0] == 0 else 3.0
            q = tuple(component / 8 for component in (rho, -2 * rho, .25 * rho, 0., 10 * rho))
            cells[owner] = CellState((lifted - winding, y, z), (winding, 0, 0), 0.125, q, rho, (b, 0., 0.))
        grid, identity = project(cells, original, 2, 2)
        expected = np.asarray(((3., -6., .75, 0., 30., 3., 1.5, 0., 0., 1.5),
                               (5., -10., 1.25, 0., 50., 5., 2.5, 0., 0., 3.5)))
        np.testing.assert_array_equal(grid, np.broadcast_to(expected[:, None, None, :], grid.shape))
        self.assertTrue(identity["exact_source_and_target_volume"])
        self.assertEqual(identity["normalized_conserved_error"], [0.] * 5)
        self.assertEqual(identity["positive_intersections"], 16)

    def test_nonuniform_wrapped_product_remap_matches_exact_polygons(self):
        original, cells = {}, {}
        axis_x = (Fraction(1, 16), Fraction(5, 16), Fraction(9, 16), Fraction(15, 16))
        widths_x = (Fraction(3, 16), Fraction(4, 16), Fraction(5, 16), Fraction(4, 16))
        for ordinal, index in enumerate(product(range(4), repeat=3)):
            owner = f"{303:016x}{ordinal:016x}"
            x, y, z = (Fraction(2*i+1, 8) for i in index)
            original[owner] = x, y, z
            lifted_x = axis_x[index[0]] + Fraction(3, 8)
            winding = lifted_x.numerator // lifted_x.denominator
            volume = float(widths_x[index[0]] / 16)
            q = tuple(volume * amount for amount in (2.+ordinal, -1.5, 0.25, 0., 3.+ordinal))
            cells[owner] = CellState((lifted_x-winding, y, z), (winding, 0, 0), volume,
                                     q, 1.+ordinal/16, (-.25, .75, .125))
        with patch("voronoi_cartesian_remap.PeriodicCover.polygons", side_effect=AssertionError("exhausted product")):
            separable, measured = project(cells, original, 4, 3)
        with patch("voronoi_cartesian_remap.cartesian_overlap_tables", return_value=None):
            reference, expected = project(cells, original, 4, 3)
        np.testing.assert_array_equal(separable, reference)
        self.assertEqual(measured, expected)
        self.assertTrue(measured["exact_source_and_target_volume"])

    def test_rest_frame_endpoint_is_translated_and_boosted_exactly(self):
        original, cells = {}, {}
        for counter, index in enumerate(product(range(2), repeat=3)):
            owner = f"{303:016x}{counter:016x}"
            point = tuple(Fraction(2 * i + 1, 4) for i in index)
            original[owner] = point
            q = (.125 * (1 + index[0]), .125 * (index[1] - .5), 0., .0625, .125 * (3 + index[2]))
            cells[owner] = CellState(point, (0, 0, 0), .125, q, 1. + index[0], (.25, 0., -.5))
        velocity = (.5, -.25, .125)
        # t = 2 translates by (1, -1/2, 1/4): whole bins of the 4^3 target,
        # so each source cell fills eight target cells of its own.
        for polygons in (False, True):
            with patch("voronoi_cartesian_remap.cartesian_overlap_tables",
                       **({"return_value": None} if polygons else {"wraps": __import__(
                           "voronoi_cartesian_remap").cartesian_overlap_tables})):
                grid, report = project(cells, original, 2, 4, frame_velocity=velocity, time=2.)
            self.assertEqual(report["frame_translation"], ["1", "-1/2", "1/4"])
            self.assertEqual(report["normalized_conserved_error"], [0.] * 5)
            for owner, cell in cells.items():
                x, y, z = (int(4 * (c + d - Fraction(1, 4))) % 4 for c, d in
                           zip(cell.point, map(Fraction, ("1", "-1/2", "1/4"))))
                expected = 8 * np.asarray(laboratory_state(cell.conserved, velocity))
                np.testing.assert_allclose(grid[x, y, z, :5], expected, rtol=0, atol=1e-15)
                self.assertEqual(grid[x, y, z, 5], cell.pressure)
        mass, momentum, energy = 2., (1., -2., .5), 7.
        moved = laboratory_state((mass, *momentum, energy), velocity)
        self.assertEqual(moved[:4], (2., 2., -2.5, .75))
        self.assertEqual(moved[4], energy + .5 - (-.5) + .0625 + .5 * mass * (.25 + .0625 + .015625))

    def test_reads_projected_rest_frame_origin_and_rejects_boosted_meshes(self):
        def word(value):
            return struct.pack(">d", value).hex().encode()

        def export(motion, velocity, shift, label=b"-"):
            rows = [b" ".join((b"openmhd-c03-projected-initial-v1", b"periodic-blast-v1", b"1", b"2",
                               motion, b"1", label)),
                    b"MODEL " + b" ".join(word(v) for v in (5 / 3, .02, 10., 1., 0., 1.)),
                    b"FRAME " + b" ".join(word(v) for v in (*velocity, *shift)),
                    b"CELL " + f"{303:016x}{0:016x}".encode() + b" " + b" ".join(word(.5) for _ in range(18)),
                    b"END 1"]
            return b"\n".join(rows) + b"\n"

        points, fixture, velocity = c03_origin(export(b"rigid-rest", (.5, -.25, .125), (-.5, .25, -.125)), 1)
        self.assertEqual((fixture, velocity), ("periodic-blast-v1", (.5, -.25, .125)))
        self.assertEqual(list(points.values()), [(Fraction(1, 2),) * 3])
        with self.assertRaisesRegex(ValueError, "same C03 projected initial mesh"):
            c03_origin(export(b"boost-b1", (2., -1., .5), (2., -1., .5)), 1)
        with self.assertRaisesRegex(ValueError, "registered rest frame"):
            c03_origin(export(b"rigid-rest", (.5, -.25, .125), (.5, -.25, .125)), 1)

    def test_rejects_mismatched_native_volume_before_projecting_material(self):
        point = (Fraction(1, 2),) * 3
        owner = f"{303:016x}{0:016x}"
        cell = CellState(point, (0, 0, 0), .5, (1., 0., 0., 0., 2.), 1., (0., 0., 0.))
        with self.assertRaisesRegex(ValueError, "independently rebuilt source cell volume"):
            project({owner: cell}, {owner: point}, 1, 2)

    def test_project_real_independently_reviewed_moving_endpoint(self):
        native = json.loads(Path("sample-native.json").read_bytes())
        origin = json.loads(Path("sample-origin.json").read_bytes())
        catalog = Path("catalog.txt").read_bytes()
        self.assertEqual(native["stdout_sha256"], origin["native_stdout_sha256"])
        self.assertEqual(sha(catalog), native["case"]["catalog_sha256"])
        self.assertEqual((native["case"]["n"], native["returncode"], native["timed_out"]), (8, 0, False))
        with gzip.open("sample-native.gz", "rb") as source:
            stream = RawLines(source)
            block, final = None, None
            while line := stream.line():
                if line.startswith(b"SNAPSHOT "):
                    self.assertIsNone(block)
                    block = [line]
                elif block is not None:
                    block.append(line)
                    if line.startswith(b"END_SNAPSHOT "):
                        final = b"".join(block)
                        block = None
            stream.finish(native)
        self.assertIsNotNone(final)
        self.assertIsNone(block)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.txt"
            snapshot.write_bytes(final)
            output = root / "projection"
            subprocess.run([sys.executable, "-B", "voronoi_cartesian_remap.py", str(snapshot),
                            "catalog.txt", "8", "8", str(output)], check=True)
            report = json.loads((output / "remap.json").read_bytes())
            grid_file = output / "grid.npz"
            self.assertEqual(sha(grid_file.read_bytes()), report["grid_sha256"])
            with np.load(grid_file, allow_pickle=False) as archive:
                grid = archive["fields"]
        self.assertGreater(report["time"], 0)
        self.assertEqual(report["snapshot_sha256"], sha(final))
        self.assertEqual(grid.shape, (8, 8, 8, 10))
        self.assertTrue(report["exact_source_and_target_volume"])
        self.assertEqual((report["source_cells"], report["target_cells"]), (512, 512))
        self.assertGreater(report["positive_intersections"], 512)
        self.assertLessEqual(max(report["normalized_conserved_error"]), 1e-10)
        self.assertGreater(grid[..., 0].min(), 0)
        self.assertGreater(grid[..., 5].min(), 0)
        output = dict(case="verified moving geometry control", physical_C03=False, origin=origin,
                      **report)
        Path("remap-control.json").write_text(json.dumps(output, sort_keys=True))
