"""Check the job dependencies and exercise rejection on a real eight-tick trajectory."""
import json
import tarfile
import unittest

from archive import CASES, DATA, SOURCE, sha
from replay import Replay
from test_flux import change


class RefinementTests(unittest.TestCase):
    case = "drift-linear-g8p16-sub2"

    @classmethod
    def setUpClass(cls):
        cls.meta = json.loads((DATA/"checks.json").read_bytes())
        cls.records = {}
        with tarfile.open(DATA/"waves.tar.xz", "r|xz") as stream:
            for member in stream:
                key, name = member.name.split("/")
                if name.endswith(".json"):
                    cls.records.setdefault(key, {})[name] = json.load(stream.extractfile(member))
                elif name == "trace.txt" and key == cls.case+"-1":
                    cls.trace = stream.extractfile(member).read().decode("ascii")

    def test_predecessor_bytes(self):
        # The digest binds the complete preceding report, including the native
        # restart and trace identifiers. An absent H/2 run needs a recorded stop.
        for case in CASES:
            previous = None
            for n in (1, 2):
                key = f"{case}-{n}"
                if previous and previous["entropy_decreases"]:
                    self.assertNotIn(key, self.records)
                    break
                record = self.records[key]
                settings = dict(case=case, level=n, binary=self.meta["binary"],
                                source=SOURCE, previous=previous)
                raw = json.dumps(settings, indent=2, sort_keys=True, allow_nan=False)+"\n"
                self.assertEqual(sha(raw.encode()), record["receipt.json"]["settings"], key)
                previous = record["report.json"]

    def test_wrong_gas_schedule(self):
        for prefix, column, value, reason in (
                ("SMOOTH ", 2, "4", "two gas clocks"),
                ("SMOOTH ", 3, "1024", "two gas clocks"),
                ("TRANSFERS ", 4, "2560", "transfer count"),
                ("FLOW ", 6, "1", "face history")):
            with self.subTest(prefix=prefix, column=column):
                text = change(self.trace, prefix, column, value)
                with self.assertRaisesRegex(ValueError, reason):
                    Replay(self.case, 1).measure(text.encode("ascii"))

    def test_wrong_continuation(self):
        start, tail = self.trace.split("\nRESUME\n")
        tail = change(tail, "PART 0 ", 2, "0.5")
        with self.assertRaisesRegex(ValueError, "restarted trajectory"):
            Replay(self.case, 1).measure((start+"\nRESUME\n"+tail).encode("ascii"))


if __name__ == "__main__":
    unittest.main()
