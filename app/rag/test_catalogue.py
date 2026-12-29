"""Regression checks for ride questions, independent of MongoDB and Gemini."""
import unittest

from visitor.catalogue import GROUPS, catalogue_answer, direct_query
from visitor.park import RIDES, name


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.chat = {}

    def ask(self, text):
        params = direct_query(text, self.chat)
        self.assertIsNotNone(params, text)
        self.chat["catalogue"] = params
        return catalogue_answer(self.chat, **params)

    def test_short_reply_and_list(self):
        self.assertIn("?", self.ask("how many"))
        self.assertIn(f"{len(RIDES)} rides", self.ask("the number of rides"))
        listing = self.ask("Which ones?")
        for key in RIDES:
            self.assertIn(name(key), listing)

    def test_alternative_wording(self):
        for q in ("How many attractions are there at Europa-Park?", "The number of rides",
                  "How many different rides do you have?", "How many rides are listed in ParkPilot?"):
            self.assertIn(f"{len(RIDES)} rides", self.ask(q))

    def test_groups_and_areas(self):
        for _, ids in GROUPS.values():
            self.assertTrue(set(ids) <= RIDES.keys())
        self.assertIn("14 roller coasters", self.ask("How many coasters?"))
        self.assertIn("5 water rides", self.ask("And water rides?"))
        self.assertIn("3 rides", self.ask("How many rides in Iceland?"))
        self.assertIn("WODAN", self.ask("List them"))

    def test_full_list_after_filtered_question(self):
        self.assertIn("5 water rides", self.ask("How many water rides?"))
        self.assertIn("5 water rides", self.ask("List them"))
        listing = self.ask("Show all rides")
        for key in RIDES:
            self.assertIn(name(key), listing)

    def test_route_context(self):
        self.chat.update(pending="start", itinerary={"stops":[{"ride_id":70},{"ride_id":86}]})
        self.assertIn("2 stops", self.ask("How many rides are in my plan?"))
        self.assertIn("Silver Star", self.ask("List them"))
        self.assertIn(f"{len(RIDES)} rides", self.ask("How many rides are there?"))
        self.assertEqual(self.chat["pending"], "start")

    def test_other_requests_go_to_agent(self):
        for q in ("How many rides can I do in six hours?", "How many rides are open today?",
                  "I want to ride Voltron", "How many minutes is the wait?", "How tall is Silver Star?"):
            self.assertIsNone(direct_query(q, self.chat), q)
