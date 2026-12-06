"""Controls for the full-period wave selections using the measured generator catalogs."""
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

import evolution_inputs as inputs


def published(relative):
    staged = Path(relative).name
    if Path(staged).is_file():
        return Path(staged).read_bytes()
    archive = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave"
    return (archive / relative).read_bytes()


def original(mesh):
    index = published(inputs.N8_INDEX[0])
    archive = json.loads(index)["archive"]
    body = published("1ef448a3a0/" + archive["name"])
    if inputs.sha(body) != archive["sha256"]:
        raise ValueError("original 8-cubed archive")
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
        return tuple(tar.extractfile(mesh + "/outputs/" + k).read()
                     for k in ("catalog.txt", "catalog.json")) + (index,)


class EvolutionInputTests(unittest.TestCase):
    def test_fixed_meshes_preserve_published_bytes_and_workflows(self):
        workflows = set()
        for mesh in ("regular", "jitter"):
            fixed, metadata, index = original(mesh)
            raw, witness = inputs.prepare(fixed, metadata, index, 8, mesh, "fixed")
            self.assertEqual(fixed, raw)
            expected = json.loads(index)["meshes"][mesh]
            self.assertEqual(witness["owners"], 512)
            self.assertEqual(witness["parent"]["receipt_sha256"], expected["receipt"])
            self.assertEqual(witness["catalog_sha256"], expected["catalog"])
            self.assertEqual(witness["parent"]["workflow"], expected["workflow"])
            self.assertEqual(json.loads(metadata)["seed"], 20261122 if mesh == "jitter" else None)
            workflows.add(expected["workflow"])
            for case in inputs.prepared_selections(witness):
                inputs.verify_selection(case, raw, inputs.encode(witness), index)
        self.assertEqual(len(workflows), 2)

    def test_rigid_velocity_preserves_ids_coordinates_and_windings(self):
        for mesh in ("regular", "jitter"):
            fixed, metadata, index = original(mesh)
            raw, witness = inputs.prepare(fixed, metadata, index, 8, mesh, "rigid")
            before, after = fixed.splitlines(), raw.splitlines()
            self.assertEqual(before[0], after[0])
            self.assertEqual(len(after), 513)
            for row, moved in zip(before[1:], after[1:]):
                prefix, vx, vy, vz, cs = row.rsplit(b" ", 4)
                self.assertEqual([vx, vy, vz, cs], [b"0"]*4)
                self.assertEqual(moved, prefix + b" 2 -1 0.5 0")
            inputs.verify_selection(inputs.prepared_selections(witness)[0], raw, inputs.encode(witness), index)

    def test_deformation_uses_initial_cross_axis_sines_on_both_meshes(self):
        for mesh in ("regular", "jitter"):
            fixed, meta, index = original(mesh)
            raw, witness = inputs.prepare(fixed, meta, index, 8, mesh, "deforming")
            for row, moved in zip(fixed.splitlines()[1:], raw.splitlines()[1:]):
                self.assertEqual(row.split()[:8], moved.split()[:8])
                x, y, z = map(float, row.split()[2:5])
                v = tuple(map(float, moved.split()[8:11]))
                for observed, coordinate in zip(v, (y, z, x)):
                    self.assertAlmostEqual(observed, 0.05*math.sin(2*math.pi*coordinate), delta=5e-17)
            inputs.verify_selection(inputs.prepared_selections(witness)[-1], raw, inputs.encode(witness), index)
        self.assertEqual(inputs.velocity_words("deforming", (0., .5, .25)), b"0 0.050000000000000003 0")
        for x in (.0625, .1875, .3125, .4375):
            self.assertEqual(inputs.cyclic_sine(x), inputs.cyclic_sine(.5-x))
            self.assertEqual(inputs.cyclic_sine(x), -inputs.cyclic_sine(x+.5))

    def test_all_sizes_use_published_distinct_parents_and_paired_caps(self):
        parents, cases = set(), set()
        for n in (8, 16, 32, 64):
            for mesh in ("regular", "jitter"):
                path, pin = inputs.index_for(n, mesh)
                index = published(path)
                self.assertEqual(inputs.sha(index), pin)
                parents.add(inputs.parent(index, n, mesh)["workflow"])
                for motion in ("fixed", "rigid", "deforming"):
                    rows = inputs.selections(n, mesh, motion)
                    self.assertEqual(len(rows), 4)
                    for row in rows:
                        wave, cap = row["wave"], row["cap_count"]
                        self.assertIn(wave, ("travelling", "standing"))
                        self.assertIn(cap, (16*n, 32*n))
                        resources = (8, "32Gi", 43200) if n == 64 else (4, "16Gi", 14400)
                        self.assertEqual((row["threads"], row["memory"], row["seconds"]), resources)
                        self.assertEqual(row["args"], ["evolve", wave, "catalog.txt", str(resources[0]), str(cap)])
                        cases.add((n, mesh, motion, wave, cap))
        self.assertEqual((len(parents), len(cases)), (8, 96))

    def test_source_changes_and_mismatched_metadata_are_rejected(self):
        reg, meta, index = original("regular")
        jit, jmeta, _ = original("jitter")
        with self.assertRaisesRegex(ValueError, "published mesh index"):
            inputs.prepare(reg, meta, index+b" ", 8, "regular", "fixed")
        for catalog, metadata in ((reg+b"\n", meta), (reg, jmeta), (jit, meta)):
            with self.assertRaisesRegex(ValueError, "original measured catalog and receipt"):
                inputs.prepare(catalog, metadata, index, 8, "regular", "fixed")
        with self.assertRaisesRegex(ValueError, "registered generator motion"):
            inputs.prepare(reg, meta, index, 8, "regular", "free")

    def test_modified_coordinates_or_velocities_fail_even_with_new_digests(self):
        fixed, meta, index = original("regular")
        raw, witness = inputs.prepare(fixed, meta, index, 8, "regular", "rigid")
        for corrupted, error in (
            (raw.replace(b" 2 -1 0.5 0\n", b" 2 1 0.5 0\n", 1), "prescribed velocity words"),
            (raw.replace(b" 0.0625 ", b" 0.0626 ", 1), "original owner and coordinate words"),
            (raw.replace(b" 0.0625 ", b" nan ", 1), "initial generator position"),
            (raw.replace(b"00000000000000490000000000000001", b"00000000000000490000000000000000", 1),
             "owner, winding or sound speed"),
            (raw+b"\n", "extra C02 catalog records"),
        ):
            self.assertNotEqual(corrupted, raw)
            updated = dict(witness, catalog_bytes=len(corrupted), catalog_sha256=inputs.sha(corrupted))
            case = inputs.prepared_selections(updated)[0]
            with self.assertRaisesRegex(ValueError, error):
                inputs.verify_selection(case, corrupted, inputs.encode(updated), index)

    def test_evolution_rejects_initial_mode_wrong_wave_cap_and_resources(self):
        fixed, meta, index = original("jitter")
        raw, witness = inputs.prepare(fixed, meta, index, 8, "jitter", "rigid")
        case = inputs.prepared_selections(witness)[0]
        encoded = inputs.encode(witness)
        for fields in (dict(args=["initial", "travelling", "catalog.txt", "4"]),
                       dict(cap_count=256), dict(wave="standing"), dict(threads=1),
                       dict(threads=True), dict(memory="2Gi"), dict(seconds=120),
                       dict(program="m2c-helix")):
            with self.assertRaisesRegex(ValueError, "full-period native selection or resources"):
                inputs.verify_selection(dict(case, **fields), raw, encoded, index)
        with self.assertRaisesRegex(ValueError, "motion catalog receipt"):
            inputs.verify_selection(case, raw, encoded+b" ", index)

    def test_low_dissipation_selection_binds_profile_and_exact_command(self):
        fixed, meta, index = original("regular")
        raw, witness = inputs.prepare(fixed, meta, index, 8, "regular", "rigid")
        case = inputs.prepared_selections(witness)[0]
        encoded = inputs.encode(witness)
        profile = inputs.LOW_DISSIPATION_POINT
        args = ["evolve-" + profile, *case["args"][1:]]
        inputs.verify_selection(dict(case, induction_transport=profile, args=args), raw, encoded, index)
        inputs.verify_selection(case, raw, encoded, index)
        for forged in (dict(case, args=args), dict(case, induction_transport=profile)):
            with self.assertRaisesRegex(ValueError, "full-period native selection or resources"):
                inputs.verify_selection(forged, raw, encoded, index)
        with self.assertRaisesRegex(ValueError, "unsupported induction transport profile"):
            inputs.verify_selection(dict(case, induction_transport="other"), raw, encoded, index)

    def test_b01_binds_boost_number_exact_command_and_base_catalog(self):
        for mesh, motion in (("regular", "rigid"), ("jitter", "fixed"), ("jitter", "rigid")):
            with self.subTest(mesh=mesh, motion=motion):
                fixed, meta, index = original(mesh)
                raw, witness = inputs.prepare(fixed, meta, index, 8, mesh, motion)
                base = inputs.prepared_selections(witness)[0]
                encoded = inputs.encode(witness)
                args = [inputs.BOOST_MODE, *base["args"][1:], "2"]
                case = dict(base, face_reconstruction=inputs.COMPACT_CELL_AVERAGES, args=args, boost=2)
                self.assertEqual(inputs.boost_velocity(case), (10., 7., -3.))
                inputs.verify_selection(case, raw, encoded, index)
                other = "jitter" if mesh == "regular" else "regular"
                for update, error in (
                    (dict(boost=True), "registered B01 boost"),
                    (dict(boost=1), "full-period native selection"),
                    (dict(args=base["args"]), "full-period native selection"),
                    (dict(face_reconstruction=inputs.QUADRATIC_CELL_AVERAGES), "fixed or rigid compact"),
                    (dict(mesh=other), "motion catalog receipt"),
                ):
                    with self.assertRaisesRegex(ValueError, error):
                        inputs.verify_selection(dict(case, **update), raw, encoded, index)

    def test_rigid_rest_frame_binds_catalog_profile_and_command(self):
        fixed, metadata, index = original("jitter")
        catalog, witness = inputs.prepare(fixed, metadata, index, 8, "jitter", "rigid")
        base = inputs.prepared_selections(witness)[0]
        profile = inputs.COMPACT_PROJECTED_INITIAL
        argv = [inputs.RIGID_REST_OPTION, "evolve-" + profile, *base["args"][1:]]
        case = dict(base, frame=inputs.RIGID_REST_FRAME, face_reconstruction=profile, args=argv)
        encoded = inputs.encode(witness)
        inputs.verify_selection(case, catalog, encoded, index)
        self.assertEqual(inputs.boost_velocity(case), (-2., 1., -.5))
        for change, message in (
            (dict(boost=1), "registered rigid mesh rest frame"),
            (dict(frame="unknown"), "registered rigid mesh rest frame"),
            (dict(face_reconstruction=inputs.COMPACT_CELL_AVERAGES), "mesh-scaled full period"),
            (dict(args=argv[1:]), "full-period native selection"),
        ):
            with self.assertRaisesRegex(ValueError, message):
                inputs.verify_selection(dict(case, **change), catalog, encoded, index)
        del case["frame"]
        with self.assertRaisesRegex(ValueError, "full-period native selection"):
            inputs.verify_selection(case, catalog, encoded, index)
        with self.assertRaisesRegex(ValueError, "registered rigid mesh rest frame"):
            inputs.boost_velocity(dict(case, frame=inputs.RIGID_REST_FRAME, motion="deforming"))

    def test_cli_publishes_four_bound_selections_and_preserves_existing_output(self):
        fixed, meta, index = original("regular")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            names = [directory / p for p in ("fixed.txt", "fixed.json", "published.json")]
            for path, body in zip(names, (fixed, meta, index)):
                path.write_bytes(body)
            dest = directory / "rigid"
            argv = [sys.executable, "-B", inputs.__file__, "prepare", "8", "regular", "rigid", *names, dest]
            subprocess.run(argv, check=True, capture_output=True)
            saved = {p.name: p.read_bytes() for p in dest.iterdir()}
            self.assertEqual(set(saved), {"catalog.txt", "catalog.json", "mesh-index.json", "selections.json"})
            self.assertEqual(saved["mesh-index.json"], index)
            rows = json.loads(saved["selections.json"])
            self.assertEqual(len(rows), 4)
            for row in rows:
                inputs.verify_selection(row, saved["catalog.txt"], saved["catalog.json"], index)
            second = subprocess.run(argv, capture_output=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertIn(b"destination already exists", second.stderr)
            self.assertEqual({p.name: p.read_bytes() for p in dest.iterdir()}, saved)


if __name__ == "__main__":
    unittest.main()
