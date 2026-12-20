"""Independent checks for the magnetic exchange supplement."""
from copy import deepcopy
import unittest
from xml.etree import ElementTree

import locality as study


class MagneticExchange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc, images = study.archive()
        study.halo.compare(doc, images)
        cls.cases = doc["cases"]

    def test_artifacts_match_archived_ranks(self):
        results = list(study.summarize(self.cases))
        figure = study.plot(results)
        ElementTree.fromstring(figure)
        self.assertEqual(study.FIGURE.read_text(encoding="utf-8"), figure)
        note = (study.HERE / "MAGNETIC_LOCALITY.md").read_text(encoding="utf-8")
        self.assertEqual(note.count("\n".join(study.table(results))), 1)
        self.assertEqual(results[-1], (8, 8, 25088, (25046, 22708, 20533)))
        article = (study.HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
        self.assertIn("25,046 of 25,088", article)
        self.assertIn("(MAGNETIC_LOCALITY.md)", article)

    def test_reject_dropped_or_misaddressed_row(self):
        for index, value, reason in ((None,None,"coverage"), (1,"1","rank"),
                                     (2,"6","tick"), (5,"0","local")):
            ranks = deepcopy(self.cases["restart8r8"]["ranks"])
            log = ranks[0]["diagnostics"]
            j = next(i for i,s in enumerate(log) if s.startswith("AVECTOR 0 3 "))
            if index is None:
                del log[j]
            else:
                tokens = log[j].split()
                tokens[index] = value
                log[j] = " ".join(tokens)
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, reason):
                study.deliveries(ranks,8,8)

    def test_reject_changed_writer(self):
        ranks = deepcopy(self.cases["restart8r8"]["ranks"])
        log = ranks[0]["diagnostics"]
        j = next(i for i,s in enumerate(log) if s.startswith("CLOSEFIELD 0 2 "))
        tokens = log[j].split()
        tokens[6] = "511"
        log[j] = " ".join(tokens)
        with self.assertRaisesRegex(ValueError,"writer"):
            study.deliveries(ranks,8,8)

    def test_reject_send_receive_imbalance(self):
        ranks = deepcopy(self.cases["restart8"]["ranks"])
        log = ranks[1]["diagnostics"]
        j = next(i for i,s in enumerate(log) if s.startswith("CLEANING 1 11 "))
        tokens = log[j].split()
        self.assertGreater(int(tokens[7]),0)
        tokens[7] = str(int(tokens[7])-1)
        log[j] = " ".join(tokens)
        with self.assertRaisesRegex(ValueError,"peer totals"):
            study.deliveries(ranks,8,4)


if __name__ == "__main__":
    unittest.main()
