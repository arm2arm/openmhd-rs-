"""Check the read-only galaxy observer without loading the frozen M1 adapter."""
import importlib.util
from pathlib import Path
import unittest


path = (Path(__file__).resolve().parents[1] / "tools" / "galaxy_python_evidence"
        / "reana_metadata_readonly_adapter.py")
spec = importlib.util.spec_from_file_location("galaxy_observer", path)
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)


class WorkflowIdentityTests(unittest.TestCase):
    def test_returned_names_can_exceed_one_dns_label(self):
        for size in (1, 63, 64, 120):
            name = "a" + "9-x" * ((size - 1) // 3) + "b" * ((size - 1) % 3)
            with self.subTest(size=size):
                self.assertEqual(observer.workflow_identity(name + ".17"), (name, 17))

    def test_only_versioned_workflow_names_are_valid(self):
        for invalid in (None, "", "a", ".1", "1a.1", "A.1", "a/b.1", "a.b.1",
                        "a.0", "a.01", "a.-1", "a.1\n", "a" * 64 + "/b.1"):
            with self.subTest(workflow=invalid):
                with self.assertRaisesRegex(observer.AdapterError, "invalid_workflow"):
                    observer.workflow_identity(invalid)


if __name__ == "__main__":
    unittest.main()
