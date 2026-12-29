"""Offline checks for answer validation. No Gemini key is needed."""
import unittest
from unittest.mock import patch

from answer import Claim, Reply, render, rider_decision, rider_measurements
from index_park import passages


class AnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {d.id: d for d in passages()}

    def test_citation_validation(self):
        doc = self.docs["ride-70-requirements"]
        claim = Claim(statement="Silver Star requires a height of at least 140 cm.",
                      evidence=doc.content, source=doc.id)
        for change in [{"source": "ride-2-requirements"}, {"evidence": "A different source."},
                       {"statement": "Silver Star needs 160 cm."}, {"statement": "Voltron needs 140 cm."},
                       {"statement": "See [other]."}, {"statement": "Visit https://example.org"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                render(Reply(claims=[claim.model_copy(update=change)], missing=[]), [doc], "Height?")
        text, sources = render(Reply(claims=[claim, claim], missing=[]), [doc], "Height?")
        self.assertEqual(text.count(doc.id), 1)
        self.assertEqual([s.id for s in sources], [doc.id])

    def test_measurements(self):
        self.assertEqual(rider_measurements("My 6-year-old is 120cm tall."), (6, 120))
        self.assertEqual(rider_measurements("My daughter just turned six and is 1.20 m."), (6, 120))
        self.assertEqual(rider_measurements("My child is 1.20 m tall and just turned six."), (6, 120))
        self.assertIsNone(rider_measurements("My kids are 115cm and 121cm."))
        self.assertIsNone(rider_measurements("An almost 6 year old who is 120 cm tall."))
        self.assertIsNone(rider_measurements("I have six hours to visit."))

    def test_boundaries(self):
        for ride, age, height, expected in [
            (2, 6, 120, "without an adult"), (2, 6, 119, "needs an adult"),
            (2, 5, 120, "needs an adult"), (2, 3, 121, "falls below"),
            (58, 6, 120, "needs an adult"), (58, 8, 130, "without an adult"),
            (25, 18, 195, "meets"), (25, 18, 196, "exceeds"),
            (70, 11, 139, "falls below"), (70, 10, 141, "falls below"),
            (70, 11, 140, "meets")]:
            with self.subTest(ride=ride, age=age, height=height):
                doc = self.docs[f"ride-{ride}-requirements"]
                self.assertIn(expected, rider_decision(doc, (age, height)))

    def test_absence_of_information(self):
        doc = self.docs["ride-61-profile"]
        empty = Reply(claims=[], missing=["duration"])
        self.assertEqual(render(empty, [doc], "Poppy Towers ride duration?")[1], [doc])
        self.assertEqual(render(empty, [doc], "How long is the queue at Poppy Towers?")[1], [])
        self.assertEqual(render(empty, [doc], "What does a battery rental cost?")[1], [])

    def test_explicit_ride_list_survives_child_questions(self):
        from visitor.language import validate_patch, simple_edit
        from visitor.dialogue import update, missing
        from visitor.park import Visit

        chat = {"draft": {}, "pending": "", "subject": []}
        text = "Plan a visit on 15 July 2027 at 10 for me and my child. Just ARTHUR, Pegasus and Silver Star."
        for ids in ([], [2], [2, 58, 70]):
            patch = validate_patch(text, {"start": "10:00", "only": True, "must": ids}, chat)
            v = update(Visit(), patch)
            for reply in ("She’s six.", "120 cm"):
                self.assertEqual(missing(v, "plan")[0], "child")
                state = dict(chat, draft=v.model_dump(), pending="child")
                action, fields = simple_edit(reply, state)
                self.assertEqual(action, "plan")
                v = update(v, validate_patch(reply, fields, state))
            self.assertEqual(v.must, [2, 58, 70])
            self.assertTrue(v.only)
            self.assertIsNone(missing(v, "plan"))

    def test_time_limit_does_not_restrict_rides(self):
        from visitor.language import validate_patch

        chat = {"draft": {}, "pending": ""}
        for text in ("I only have six hours.", "Not just Voltron.", "Just Silver Star if possible."):
            patch = validate_patch(text, {}, chat)
            self.assertFalse(patch.get("only"))
        self.assertEqual(validate_patch("Only Voltron & Silver Star.", {}, chat)["must"], [86, 70])

    def test_missing_configuration(self):
        from fastapi import HTTPException
        from api import Question, qa
        with patch.dict("os.environ", {"GOOGLE_API_KEY": "", "GEMINI_API_KEY": ""}):
            with self.assertRaises(HTTPException) as caught:
                qa(Question(question="Where is ARTHUR?"))
            self.assertEqual(caught.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
