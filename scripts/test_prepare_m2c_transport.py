"""Regression tests for the runnable F01 and F02 REANA input sets."""

import gzip
import hashlib
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_m2c_transport as jobs


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TransportPreparationTests(unittest.TestCase):
    def check_matrix(self, benchmark, variants):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "cases"
            plan = jobs.prepare(benchmark, batch)
            self.assertEqual(plan, read(batch / "plan.json"))
            kinds = ("fixed", "comoving", "deforming")
            meshes = ("regular", "original", "fresh-a", "fresh-b")
            levels = (8, 16, 32)
            expected = set(itertools.product(kinds, meshes, variants, levels))
            observed = set()
            workflows = set()
            first = batch / plan["cases"][0]["directory"]
            for row in plan["cases"]:
                folder = batch / row["directory"]
                selection = read(folder / "selection.json")
                variant = selection["mean" if benchmark == "F01" else "field"]
                observed.add((selection["motion"], selection["mesh"], variant, selection["n"]))
                self.assertEqual(selection["benchmark"], benchmark)
                if benchmark == "F02":
                    self.assertEqual(selection["mean"], "zero")
                self.assertRegex(row["workflow"], r"^openmhd-[a-z0-9-]+[.]1$")
                workflows.add(row["workflow"])
                payload = read(folder / "payload.json")["input_sha256"]
                self.assertEqual(
                    payload,
                    {**selection["inputs"], "selection.json": sha(folder / "selection.json")},
                )
                self.assertEqual(row["payload_sha256"], sha(folder / "payload.json"))
                self.assertEqual(row["inputs"], {**payload, "payload.json": row["payload_sha256"]})
                self.assertEqual(row["workflow_sha256"], sha(folder / "reana.yaml"))
                self.assertEqual(
                    set(row["inputs"]), set(read(folder / "reana.yaml")["inputs"]["files"])
                )
                self.assertEqual(selection["threads"], 2)
                for name in (*selection["inputs"], "reana.yaml"):
                    self.assertTrue((folder / name).samefile(first / name))
            self.assertEqual(observed, expected)
            self.assertEqual(len(plan["cases"]), len(workflows))
            self.assertEqual(len(workflows), len(expected))
            for name, pin in plan["cases"][0]["inputs"].items():
                self.assertEqual(sha(first / name), pin)
            self.assertEqual(plan["mode"], "preparation")

    def test_fourier_stages_all_72_distinct_cases_and_both_harmonic_means(self):
        self.check_matrix("F01", ("zero", "imposed"))

    def test_compact_stages_all_144_crossings_in_48_three_resolution_ladders(self):
        self.check_matrix("F02", ("sphere", "tube_x", "tube_y", "tube_z"))

    def test_each_case_has_the_measured_executable_and_imported_driver(self):
        for benchmark in ("F01", "F02"):
            matrix, inputs, lineage = jobs.materials(benchmark, jobs.ROOT)
            self.assertEqual(lineage["parent"], "aa6d52dd-eb7b-417e-a45f-8095cc601e4e")
            self.assertEqual(lineage["python_import"], "c367fac8-6da7-4b9c-ac24-8bcb0fca4dec")
            self.assertEqual(lineage["source"], "c3ff2b0b26de46ed725c56af252387ab89dea46e")
            self.assertEqual(lineage["protocol"], "3b5f79f30a93b25bd454dbcafee6a54a9d08b51b")
            elf = gzip.decompress(inputs["m2c-one-box.gz"])
            expected = "130cf263fac1e3783629f93afbf63b34e11f5e38831fe7c56d706a9662cb0004"
            self.assertEqual(lineage["binary_sha256"], expected)
            self.assertEqual(hashlib.sha256(elf).hexdigest(), expected)
            self.assertEqual(len(elf), 862712)
            self.assertEqual(matrix["benchmark"], benchmark)
            self.assertIn(matrix["command"].split()[-1], inputs)

    def test_staged_drivers_import_in_isolation_with_the_requested_resources_and_outputs(self):
        for benchmark, variant, module in (
            ("F01", "imposed", "m2c_one_box"),
            ("F02", "tube-z", "m2c_compact_transport"),
        ):
            with tempfile.TemporaryDirectory() as temp:
                destination = Path(temp) / "single"
                key = f"{benchmark.lower()}-deforming-fresh-b-{variant}-n32"
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        jobs.__file__,
                        benchmark,
                        str(destination),
                        "--case",
                        key,
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                (row,) = read(destination / "plan.json")["cases"]
                self.assertEqual(row["directory"], key)
                folder = destination / key
                spec = read(folder / "reana.yaml")
                (step,) = spec["workflow"]["specification"]["steps"]
                self.assertEqual(step["kubernetes_cpu_request"], "2")
                self.assertEqual(step["kubernetes_cpu_limit"], "2")
                self.assertEqual(step["kubernetes_memory_limit"], "8Gi")
                argv = step["commands"][0].split()
                self.assertEqual(argv[-5:], ["timeout", "7200", "python3", "-B", module + ".py"])
                self.assertTrue(
                    {
                        "OPENBLAS_NUM_THREADS=1",
                        "MKL_NUM_THREADS=1",
                        "OMP_NUM_THREADS=1",
                        "RAYON_NUM_THREADS=2",
                    }
                    <= set(argv)
                )
                outputs = {"native.stderr", "trajectory.jsonl", "observations.npz", "result.json"}
                if benchmark == "F02":
                    outputs.add("native.bin")
                self.assertEqual(set(spec["outputs"]["files"]), outputs)
                command = (
                    "from pathlib import Path; import importlib,sys; "
                    "driver=importlib.import_module(sys.argv[1]); print(callable(driver.execute)); "
                    "print(*sorted(str(Path(sys.modules[p.stem].__file__).resolve()) "
                    "for p in Path.cwd().glob('*.py')),sep='\\n')"
                )
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", command, module],
                    cwd=folder,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=35,
                )
                self.assertEqual(
                    proc.stdout.splitlines(),
                    ["True", *sorted(str(f.resolve()) for f in folder.glob("*.py"))],
                )
                self.assertFalse(any((folder / name).exists() for name in outputs))

    def test_low_dissipation_cli_stages_the_verified_compact_inputs(self):
        key = "f02-deforming-fresh-a-sphere-n32"
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "candidate"
            subprocess.run(
                [sys.executable, "-B", str(jobs.ROOT / "scripts/prepare_m2c_transport.py"),
                 "F02", str(destination), "--case", key,
                 "--transport", "low-dissipation-point-v1"],
                check=True,
                capture_output=True,
                timeout=60,
            )
            plan = read(destination / "plan.json")
            staged, = plan["cases"]
            folder = destination / staged["directory"]
            selection = read(folder / "selection.json")
            self.assertEqual(staged["directory"], key)
            self.assertEqual(plan["mode"], "preparation")
            self.assertEqual(selection["transport"], "low-dissipation-point-v1")
            self.assertEqual(selection["geometry"], "single-tessellation-v1")
            self.assertEqual(selection["source"], "1ac1e48f9db0948c9c48716eb4a730c813001585")
            self.assertEqual(selection["protocol"], "6fc232f21ad6967a658ee540b5f8632305311124")
            self.assertEqual(selection["python_import"], "ff68ad90-cca7-41e9-aa93-da88c0fb321b")
            executable = gzip.decompress((folder / jobs.PROGRAM).read_bytes())
            self.assertEqual(hashlib.sha256(executable).hexdigest(), selection["binary_sha256"])
            self.assertEqual(selection["binary_sha256"],
                             "6010de0ab3c6448d7f19b1203465a2df2803f673d8bb393ea1fdee810fd6a279")
            self.assertEqual({n: sha(folder / n) for n in staged["inputs"]}, staged["inputs"])
            with self.assertRaisesRegex(ValueError, "requires F02"):
                jobs.prepare("F01", Path(temp) / "wrong", transport=jobs.LOW_DISSIPATION)
            self.assertFalse((Path(temp) / "wrong").exists())

    def test_corrupt_build_or_driver_archive_cannot_publish_a_case(self):
        with tempfile.TemporaryDirectory() as temp:
            for benchmark, corrupt in (("F01", jobs.NATIVE), ("F02", jobs.DRIVERS)):
                root = Path(temp) / benchmark
                for name in (jobs.NATIVE, jobs.DRIVERS):
                    original = jobs.ROOT / "tests/reference" / name
                    copy = root / "tests/reference" / name
                    copy.parent.mkdir(parents=True)
                    if name == corrupt:
                        copy.write_bytes(original.read_bytes()[:-1])
                    else:
                        copy.symlink_to(original)
                dest = root / "output"
                with self.assertRaisesRegex(ValueError, "Archive digest"):
                    jobs.prepare(benchmark, dest, root=root)
                self.assertFalse(dest.exists())

    def test_changed_campaign_rejected_before_writing_any_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            (root / "tests").mkdir(parents=True)
            (root / "tests/reference").symlink_to(
                jobs.ROOT / "tests/reference", target_is_directory=True
            )
            directory = root / "benchmarks/m2/advection"
            directory.mkdir(parents=True)
            original = read(jobs.ROOT / "benchmarks/m2/advection/campaign.json")
            original["resources"]["timeout_seconds"] += 1
            (directory / "campaign.json").write_text(json.dumps(original))
            dest = Path(temp) / "batch"
            with self.assertRaisesRegex(ValueError, "Registered campaign changed"):
                jobs.prepare("F01", dest, root=root)
            self.assertFalse(dest.exists())

    def test_repeated_or_unknown_case_preserves_the_existing_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "run"
            key = "f01-fixed-original-zero-n8"
            jobs.prepare("F01", batch, key)
            before = {f.relative_to(batch): sha(f) for f in batch.rglob("*") if f.is_file()}
            with self.assertRaises(FileExistsError):
                jobs.prepare("F02", batch)
            self.assertEqual(
                before, {f.relative_to(batch): sha(f) for f in batch.rglob("*") if f.is_file()}
            )
            with self.assertRaisesRegex(ValueError, "Unknown transport case"):
                jobs.prepare("F01", Path(temp) / "bad", "f01-fixed-original-zero-n9")
            self.assertFalse((Path(temp) / "bad").exists())

    def test_midway_staging_failure_does_not_leave_a_publishable_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "cases"
            with (
                patch.object(jobs.os, "link", side_effect=OSError("short write")),
                self.assertRaisesRegex(OSError, "short write"),
            ):
                jobs.prepare("F02", batch)
            self.assertFalse(batch.exists())
            self.assertEqual(list(Path(temp).iterdir()), [])
