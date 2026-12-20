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

    def test_field_requests_and_manuscript(self):
        rows = list(study.requests(self.cases))
        self.assertEqual(rows[-1], (8, 8, 20069, 148, 316, 20533, 25088))
        for _, _, gas, review, writer, received, total in rows:
            self.assertEqual(gas + review + writer, received)
            self.assertLessEqual(received, total)
        note = (study.HERE / "MAGNETIC_LOCALITY.md").read_text(encoding="utf-8")
        self.assertEqual(note.count("\n".join(study.field_table(rows))), 1)
        article = (study.HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
        self.assertEqual(article.count(study.field_finding(rows[-1])), 1)

    def test_writer_overlap_at_close_and_reopening(self):
        rows = study.deliveries(self.cases["restart8r8"]["ranks"], 8, 8)
        close, reopen = rows[0][:2]
        self.assertEqual((close.owned, close.gas, close.review, close.writer), (48, 384, 1, 79))
        self.assertEqual((reopen.gas, reopen.review, reopen.writer), (384, 0, 0))
        for rank, history in enumerate(rows):
            for tick, record in zip(study.TICKS, history, strict=True):
                if rank or tick in (3, 7, 11):
                    self.assertEqual(record.writer, 0)
                if tick in (3, 7, 11):
                    self.assertEqual(record.review, 0)

    def test_reject_changed_overlap_even_with_same_field_totals(self):
        cases = deepcopy(self.cases)
        log = cases["restart8r8"]["ranks"][0]["diagnostics"]
        j = next(i for i, s in enumerate(log) if s.startswith("CLOSEGAS 0 2 "))
        tokens = log[j].split()
        self.assertEqual(tokens[7], "433")
        # A plausible union shifts one row from the writer to the review.
        # Rank zero still receives the full field, so the totals agree.
        tokens[7] = "434"
        log[j] = " ".join(tokens)
        with self.assertRaisesRegex(ValueError, "changed the magnetic requests"):
            list(study.requests(cases))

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
