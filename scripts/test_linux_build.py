"""Small fixtures for the source-only Linux build preparer."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import prepare_linux_build as build


class LinuxBuildTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.repo = self.temp/"repo"
        self.dest = self.temp/"upload"
        self.cache = self.temp/"cargo"
        self.repo.mkdir()
        self.stack.enter_context(patch.object(build, "ROOT", self.repo))
        self.stack.enter_context(patch.object(build, "SOURCES", ("Cargo.lock", "apps", "crates")))
        self.stack.enter_context(patch.dict(os.environ, {"CARGO_HOME": str(self.cache)}))
        self.dep = self.cache/"registry/cache/index.crates.io-test/probe-1.0.0.crate"
        self.dep.parent.mkdir(parents=True)
        self.dep.write_bytes(b"fixture bytes")
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        lock = ('[[package]]\nname="probe"\nversion="1.0.0"\n'
                f'source="{registry}"\nchecksum="{build.sha(self.dep.read_bytes())}"\n')
        items = {"Cargo.lock": lock, "apps/openmhd-mpi/Cargo.lock": "package=[]\n",
                 "crates/lib.rs": "fn stub() {}\n"}
        for path in build.DRIVERS:
            items[path] = "IMAGE = 'test@sha256:" + "a"*64 + "'\n"
        for path, data in items.items():
            dest = self.repo/path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(data)
        for args in (["init", "-q"], ["add", "."], ["commit", "--no-gpg-sign", "-qm", "fixture"]):
            subprocess.run(["git", "-c", "user.name=REANA test", "-c", "user.email=t@example.invalid",
                            *args], cwd=self.repo, check=True)

    def test_build_uses_only_selected_inputs(self):
        (self.repo/".env").write_text("private fixture")
        (self.cache/"credentials.toml").write_text("private fixture")
        build.prepare(self.dest, False, None, None)
        plan = json.loads((self.dest/"build-input.json").read_bytes())
        spec = json.loads((self.dest/"reana.yaml").read_bytes())
        self.assertEqual(plan["source_revision"], build.git("rev-parse", "HEAD").decode().strip())
        self.assertEqual(spec["outputs"]["files"], ["build.json"])
        for name, record in plan["archives"].items():
            data = b"".join((self.dest/p).read_bytes() for p in record["parts"])
            self.assertEqual(build.sha(data), record["sha256"])
            self.assertNotIn(b"private fixture", data)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
                files = {f.name for f in archive if f.isfile()}
                self.assertEqual(files, {"Cargo.lock", "apps/openmhd-mpi/Cargo.lock", "crates/lib.rs"}
                                 if name == "source.tar" else {self.dep.name})

    def test_mpi_selects_its_lock_and_exports_solver(self):
        self.dep.unlink()
        build.prepare(self.dest, True, "cosmic-box-mpi", None)
        spec = json.loads((self.dest/"reana.yaml").read_bytes())
        self.assertEqual(spec["outputs"]["files"], ["build.json", "solver"])
        step, = spec["workflow"]["specification"]["steps"]
        self.assertEqual(step["kubernetes_cpu_limit"], step["kubernetes_cpu_request"])
        self.assertIn(build.sha((self.dest/"build-input.json").read_bytes()), step["commands"][0])

    def test_changed_sources_are_rejected(self):
        (self.repo/"crates/lib.rs").write_text("// newer local edit\n")
        with self.assertRaisesRegex(ValueError, "Commit build inputs"):
            build.prepare(self.dest, False, None, None)
        self.assertFalse(self.dest.exists())

    def test_changed_registry_archive_is_rejected(self):
        self.dep.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Missing authenticated"):
            build.prepare(self.dest, False, None, None)
        self.assertFalse(self.dest.exists())

    def test_invalid_cargo_targets_are_rejected(self):
        for args in [(False, "demo", None), (True, "demo", "package"),
                     (False, "../demo", "package"), (True, "--help", None)]:
            with self.assertRaises(ValueError):
                build.prepare(self.dest, *args)
        self.assertFalse(self.dest.exists())
