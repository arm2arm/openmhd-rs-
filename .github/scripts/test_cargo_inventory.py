"""Check the inventory against every active lockfile without a registry cache."""

import csv
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("inventory", ROOT / "scripts/cargo_license_inventory.py")
inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory)


class CargoInventory(unittest.TestCase):
    def test_inventory_matches_locks(self):
        path = ROOT / "docs/licenses/cargo-inventory.tsv"
        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        for row in rows:
            self.assertTrue(row["declared_license"].strip(), row["crate"])
        recorded = [
            (r["crate"], r["version"], r["crate_sha256"], r["lockfiles"].split(","))
            for r in rows
        ]
        locked = [
            (name, version, checksum, scopes)
            for (name, version), (checksum, scopes) in sorted(inventory.locked_packages().items())
        ]
        self.assertEqual(recorded, locked, "Review changes and regenerate the inventory per docs/DEPENDENCIES.md")


if __name__ == "__main__":
    unittest.main()
