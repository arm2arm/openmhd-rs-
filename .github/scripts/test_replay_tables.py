import importlib.util
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "benchmarks" / "replay_tables.py"
SPEC = importlib.util.spec_from_file_location("replay_tables", SOURCE)
TABLES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TABLES)


class ReplayTables(unittest.TestCase):
    def replay(self, script, text):
        with tempfile.TemporaryDirectory() as place:
            (Path(place) / "rows.py").write_text(script)
            readme = Path(place) / "README.md"
            readme.write_text("<!-- replay: python3 rows.py -->\n\n" + text)
            return list(TABLES.missing(readme))

    def test_reports_only_changed_lines(self):
        script = "print('| a | 1.0% |\\n\\n| b | 2.0% |'); raise SystemExit(1)"
        same = self.replay(script, "| a | 1.0% |\n| b | 2.0% |\n")
        self.assertEqual(same, [("python3 rows.py", [])])
        changed = self.replay(script, "| a | 1.0% |\n| b | 2.1% |\n")
        self.assertEqual(changed, [("python3 rows.py", ["| b | 2.0% |"])])

    def test_rejects_errors_and_empty_output(self):
        for script in ("raise ValueError('x')", "pass"):
            with self.assertRaises(RuntimeError):
                self.replay(script, "")


if __name__ == "__main__":
    unittest.main()
