"""Run live, English multi-turn conversations. Keep only anonymous results."""
import csv
import sys
from pathlib import Path

from test_visits import VisitTests, URL
from visitor.park import WATER


def check(case, ask):
    if case == "preferences":
        assert ask("I only have six hours.")["pending"] == "datetime"
        assert ask("July 15th, 2027 at 10am.")["pending"] == "preference"
        assert len(ask("Whatever you recommend.")["ids"]) > 1
        a = ask("Actually, make Voltron a must, and avoid all water rides.")
        assert 86 in a["ids"] and not WATER.intersection(a["ids"])
        b = ask("What is Silver Star like?")
        assert not b["ids"] and b["preferences"] == a["preferences"]
        assert any(x["id"].startswith("ride-70-") for x in b["sources"])
        assert set(ask("Sounds good. Add it.")["preferences"]["must"]) == {86,70}
        d = ask("Forget about Voltron.")
        assert 86 not in d["ids"] and 70 in d["ids"]
        assert ask("Save this trip.")["saved_trip_id"]
        assert not ask("Actually, forget everything. Let's start again.")["preferences"]["day"]
    elif case == "scope":
        d = ask("I only have six hours starting at 10 on 15 July 2027 and want to ride Voltron.")
        assert 86 in d["ids"] and len(d["ids"]) > 1
        assert ask("Actually I only want to ride Voltron.")["ids"] == [86]
        assert ask("Do it twice instead.")["ids"] == [86,86]
        assert len(ask("I don't just want to ride Voltron. Add other rides as well.")["ids"]) > 2
    elif case == "children":
        d = ask("Plan a visit on 15 July 2027 at 10 for me and my child. Just ARTHUR, Pegasus and Silver Star.")
        assert d["pending"] == "child"
        assert ask("She's six.")["pending"] == "child"
        assert set(ask("120 cm")["ids"]) == {2,58}
        assert ask("Replan with her riding alone.")["ids"] == [2]
    elif case == "waits":
        assert ask("What's the line like at Voltron on July 15 2027?")["pending"] == "start"
        a = ask("10")
        assert a["predictions"][0]["arrival"] == "10:00"
        b = ask("How about Silver Star?")
        assert b["predictions"][0]["ride_id"] == 70 and not b["ids"]
        c = ask("When would the queue there be shortest?")
        assert c["predictions"][0]["ride_id"] == 70
        assert c["predictions"][0]["estimated_wait_minutes"] <= b["predictions"][0]["estimated_wait_minutes"]
    elif case == "mixed":
        d = ask("Where can I rent a stroller and what is the estimated wait for Silver Star on 15 July 2027 at 10:25?")
        assert d["sources"] and any(w in d["answer"].lower() for w in ("stroller", "pushchair"))
        assert d["predictions"][0]["estimated_wait_minutes"] == 35.4 and not d["ids"]
    elif case == "winter":
        d = ask("On 15 December 2027 at noon I only want to visit Atlantica, Fjord Rafting, Tirol and Silver Star. Plan the order.")
        assert d["ids"] == [70] and {s["ride_id"] for s in d["itinerary"]["omitted"]} == {6,30,79}
    elif case == "priority":
        d = ask("Plan and save my six-hour trip on 15 July 2027 starting at 10:00. Include Voltron, Silver Star if there's time, but skip water rides.")
        assert d["preferences"]["optional"] == [70] and 86 in d["ids"]
        assert not WATER.intersection(d["ids"]) and d["saved_trip_id"]
    elif case == "capacity":
        d = ask("Can I fit all 35 rides in one hour, starting at 10 on 15 July 2027?")
        assert 0 < len(d["ids"]) < 35 and "35" in d["answer"] and d["itinerary"]["available_min"] == 60
    elif case == "location":
        d = ask("I'm next to Silver Star at noon on 15 July 2027 with three hours left. I've done Voltron and WODAN already. Choose for me.")
        assert d["itinerary"]["origin_id"] == 70 and not {86,87}.intersection(d["ids"])
    elif case == "spelling":
        d = ask("I want to see Voltronn, Bluefire and Wodan on 2027-07-15 at 10.")
        assert set(d["ids"]) == {86,93,87} and not d["preferences"]["duration"]
    elif case == "early":
        assert ask("I've got five hours from 8am on July 15 2027. Please fit in Voltron and Wodan.")["pending"] == "shift"
        assert ask("The first one.")["itinerary"]["deadline"] == "13:00"
    elif case == "full_day":
        d = ask("I'm free the whole day July 15th 2027. Happy for you to decide.")
        assert d["itinerary"]["start"] == "09:00" and d["itinerary"]["deadline"] == "18:00"
    elif case == "save":
        d = ask("Plan and save my visit on 15 July 2027 from 10:00 for six hours. Only visit Voltron and Silver Star.")
        assert d["saved_trip_id"] and set(d["ids"]) == {86,70} and len(d["ids"]) == 2
        assert set(d["tools_used"]) >= {"search_park", "predict_wait", "plan_itinerary", "save_trip"}
        assert "plan_itinerary" in d["agent_calls"]
    else:
        raise ValueError(case)


def run(case):
    session = VisitTests()
    session.setUp()
    rows = []

    def ask(text):
        result = session.send(text)
        result["ids"] = session.ids(result)
        rows.append(dict(case=case, turn=len(rows)+1, message=text,
                         agent_calls=" ".join(result["agent_calls"]), tools=" ".join(result["tools_used"]),
                         fallback=result["recovery"], pending=result["pending"], stops=len(result["ids"]),
                         bookmarked=bool(result["saved_trip_id"]), answer=result["answer"],
                         evidence=" ".join(s["id"] for s in result["sources"])))
        if result["saved_trip_id"]:
            path = URL + "/history/saved/" + result["saved_trip_id"]
            assert session.client.get(path, timeout=30).json()["itinerary"] == result["itinerary"]
        return result

    try:
        check(case, ask)
        print(case, len(rows), "turns checked", flush=True)
        return rows
    except Exception:
        if rows:
            print(case, len(rows), rows[-1]["tools"], rows[-1]["answer"][:220])
        raise
    finally:
        session.doCleanups()


if __name__ == "__main__":
    scenarios = "preferences scope children waits mixed winter priority capacity location spelling early full_day save".split()
    records = []
    failures = []
    for case in sys.argv[1:] or scenarios:
        try:
            records.extend(run(case))
        except Exception as exc:
            failures.append((case, type(exc).__name__, exc.__traceback__.tb_next.tb_lineno))
    if failures:
        raise SystemExit(str(failures))
    if not sys.argv[1:]:
        Path("evaluation").mkdir(exist_ok=True)
        with Path("evaluation/agent_cases.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)
        print(len(records), "turns checked")
