"""Check the live API with disposable, cookie-isolated conversations."""
import os
import unittest
from uuid import uuid4
import requests

from visitor.park import DISTANCE, RIDES, WATER, clock, minutes

URL = os.getenv("PARKPILOT_API", "http://127.0.0.1:8003")
SUMMER = {"day":"2027-07-15", "start":"10:00", "duration":360}


class VisitTests(unittest.TestCase):
    def setUp(self):
        self.client = requests.Session()
        self.sid = None
        self.created = set()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        # Restrict cleanup to IDs returned by this test's own POST requests.
        try:
            for kind, entry in self.created:
                self.client.delete(f"{URL}/history/{kind}/{entry}", timeout=8).raise_for_status()
        finally:
            self.client.close()

    def send(self, text="", action="chat", **changes):
        message = dict(action=action, controls=changes, session_id=self.sid, text=text)
        result = self.client.post(URL+"/ask", json=message, timeout=100)
        self.assertEqual(result.status_code,200,result.text[:150])
        data = result.json()
        self.sid = data["session_id"]
        self.created.add(("recent", self.sid))
        if data["saved_trip_id"]:
            self.created.add(("saved", data["saved_trip_id"]))
        self.assertTrue(data["answer"])
        if data["itinerary"]:
            self.timeline(data["itinerary"])
        return data

    def build(self, **kwargs):
        return self.send(action="update", **{**SUMMER, **kwargs})

    def timeline(self, p):
        now = minutes(p["start"])
        for stop in p["stops"]:
            now += stop["break_before"] + stop["walk_min"]
            self.assertEqual(clock(now), stop["arrival"])
            self.assertEqual(clock(now//10*10), stop["slot"])
            self.assertGreaterEqual(stop["queue_min"],stop["predicted_wait"])
            now += stop["queue_min"] + stop["visit_min"]
            self.assertEqual(clock(now), stop["finish"])
        now += p["return_min"]
        self.assertEqual(clock(now),p["return_at"])
        self.assertEqual(now+p["spare_min"]+p["reserve_min"], minutes(p["deadline"]))
        self.assertGreaterEqual(p["spare_min"],0)
        self.assertEqual(sum(p[k+"_min"] for k in ("walking","queue","visits","rest","reserve","spare")),
                         p["available_min"])

    def ids(self, result):
        return [s["ride_id"] for s in (result["itinerary"] or {}).get("stops",[])]

    def test_all_rides_and_matrix(self):
        self.assertEqual(len(RIDES),35)
        for i in DISTANCE:
            for j in DISTANCE:
                self.assertEqual(DISTANCE[i][j], DISTANCE[j][i])
                if i!=j:
                    self.assertGreater(DISTANCE[i][j],0)
        for key in RIDES:
            with self.subTest(ride=key):
                d = self.build(day="2026-07-15",must=[key],only=True)
                self.assertEqual(self.ids(d),[key])
                self.assertIn("search_park",d["tools_used"])
                self.assertIn("predict_wait",d["tools_used"])
                self.assertIn("plan_itinerary",d["tools_used"])
                for source in d["sources"]:
                    self.assertEqual(source["url"], RIDES[key]["official_en"])

    def test_budget_and_scope(self):
        d = self.build(must=[86], optional=[70],water_free=True)
        self.assertIn(86,self.ids(d))
        self.assertIn(70,self.ids(d))
        self.assertFalse(set(self.ids(d)) & WATER)
        self.assertGreater(len(self.ids(d)),2)
        self.assertEqual(len(set(self.ids(d))),len(self.ids(d)))
        self.assertEqual(self.ids(self.build(must=[86],only=True)),[86])

    def test_repetition(self):
        d = self.build(must=[86,86],only=True)
        self.assertEqual(self.ids(d),[86,86])
        a,b=d["itinerary"]["stops"]
        self.assertNotEqual(a["slot"],b["slot"])

    def test_inside_park(self):
        d=self.build(completed=[86,87], origin=70, choose=True, rest=20, slow=True, duration=180)
        self.assertFalse({86,87} & set(self.ids(d)))
        p=d["itinerary"]
        self.assertEqual(p["origin"],"Silver Star")
        self.assertEqual(p["rest_min"],20)
        self.assertEqual(p["stops"][0]["walk_m"],DISTANCE[70][self.ids(d)[0]])

    def test_hours_and_future(self):
        d=self.build(day="2029-07-15",start="11:37",only=True,must=[87])
        self.assertIn("Estimated opening hours", d["answer"])
        self.assertEqual(d["itinerary"]["start"],"11:37")
        d=self.build(day="2027-02-15")
        self.assertEqual(d["pending"],"day")
        self.assertIsNone(d["itinerary"])
        self.assertEqual(self.build(start="08:00")["pending"],"shift")
        self.assertEqual(self.send("The first one")["itinerary"]["deadline"],"14:00")

    def test_weather_and_retirement(self):
        d=self.build(day="2027-12-15",start="12:00",must=[6,30,79,25,70],only=True)
        self.assertEqual(self.ids(d),[70])
        self.assertEqual(len(d["itinerary"]["omitted"]),4)
        self.assertIn("mir-retirement",[r["id"] for r in d["sources"]])

    def test_child_and_boundary(self):
        self.assertEqual(self.build(must=[2,58,70],only=True,child=True)["pending"],"child")
        self.assertEqual(self.send("She's six")["pending"],"child")
        d=self.send("120 cm")
        self.assertEqual(set(self.ids(d)),{2,58})
        self.assertEqual(self.ids(self.send(action="update",alone=True)),[2])
        d=self.build(age=9,height=196,must=[27],only=True)
        self.assertIn("195",d["answer"])

    def test_no_budget(self):
        d=self.build(must=[86,87,70],duration=None)
        self.assertEqual(set(self.ids(d)),{86,87,70})
        self.assertIn("return",d["answer"].lower())

    def test_impossible(self):
        d=self.build(duration=1,must=[86],only=True)
        self.assertIsNone(d["itinerary"])
        self.assertIn("Skipped",d["answer"])
        d=self.build(must=list(RIDES),duration=60,only=True)
        self.assertEqual(len(self.ids(d))+len(d["itinerary"]["omitted"]),35)

    def test_preference_prompt(self):
        self.assertEqual(self.send(action="update",duration=360)["pending"],"datetime")
        self.assertEqual(self.send(action="update",day="2027-07-15")["pending"],"start")
        self.assertEqual(self.send("10")["pending"],"preference")
        self.assertGreater(len(self.ids(self.send("Either is fine"))),1)

    def test_history(self):
        d=self.build(only=True,must=[86])
        sid=self.sid
        saved=self.send(action="save")["saved_trip_id"]
        self.assertTrue(saved)
        self.assertEqual(self.send(action="save")["saved_trip_id"],saved)
        for fields in [dict(day="2027-07-16"),dict(start="11:00"),dict(must=[70])]:
            self.assertEqual(self.send(action="draft",**fields)["tools_used"],[])
        self.assertIsNone(self.send(action="save")["saved_trip_id"])
        self.assertEqual(self.ids(self.send(action="update")),[70])
        self.assertEqual(self.send(action="new")["preferences"]["must"],[])
        self.assertNotEqual(sid,self.sid)
        path=URL+"/history/saved/"+saved
        self.assertEqual(requests.get(path,timeout=8).status_code,404)
        self.assertEqual(self.client.get(path,timeout=8).json()["itinerary"],d["itinerary"])
        self.assertEqual(len(self.client.get(URL+"/history",timeout=8).json()["saved"]),1)
        self.assertTrue(self.client.delete(path,timeout=8).json()["removed"])
        self.assertEqual(self.client.get(path,timeout=8).status_code,404)

    def test_ambiguous_input(self):
        d = self.send(action="draft", must=[86], only=True, **SUMMER)
        self.assertTrue(d["needs_update"])
        self.assertEqual(self.send("Add it.")["tools_used"], [])
        self.assertEqual(self.send(action="update")["preferences"]["must"], [86])
        self.assertEqual(self.send(action="draft",duration=None)["preferences"]["duration"], None)
        self.assertEqual(self.ids(self.send(action="update")), [86])

    def test_remove_one_priority(self):
        self.build(must=[70,86])
        d = self.send("I don't want to ride Voltron.")
        self.assertEqual(d["preferences"]["must"], [70])
        self.assertNotIn(86, self.ids(d))
        self.assertIn(70, self.ids(d))
        b = self.send("Can you save time by starting somewhere else?")
        self.assertIsNone(b["saved_trip_id"])
        self.assertEqual(b["pending"], "origin")
        self.assertEqual(self.send("Silver Star")["itinerary"]["origin_id"], 70)

    def test_standard_duration(self):
        d = self.send(action="update",day="2027-07-15",start="10:25",end="16:25",must=[70],count=5)
        self.assertEqual(len(self.ids(d)),5)
        self.assertEqual(d["itinerary"]["available_min"],360)
        self.assertEqual(d["itinerary"]["deadline"],"16:25")
        self.assertEqual(self.send(action="update",duration=360)["itinerary"]["stops"],d["itinerary"]["stops"])

    def test_validation_and_retry(self):
        for obj in [{},{"question":"Hi"},{"action":"update","controls":{"must":[999]}},
                    {"action":"update","controls":{"day":"2027-02-30"}}]:
            self.assertEqual(self.client.post(URL+"/ask",json=obj,timeout=5).status_code,422)
        payload=dict(action="update",controls={**SUMMER,"must":[86]},request_id=uuid4().hex)
        a=self.client.post(URL+"/ask",json=payload,timeout=30)
        self.assertEqual(a.status_code,200)
        self.created.add(("recent", a.json()["session_id"]))
        self.assertEqual(a.json(),self.client.post(URL+"/ask",json=payload,timeout=10).json())


if __name__ == "__main__":
    unittest.main()
