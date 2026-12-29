"""Offline retrieval checks. The separate answer evaluation belongs to Task 2c-4."""
import csv
import math
from index_park import ROOT, passages, sources
from retrieve import ParkSearch

# Each row identifies the supporting passages needed together, not an answer string.
CHECKS = [
    ("What limits apply to a 115 cm six year old on Arthur and Pegasus?", "ride-2-requirements ride-58-requirements"),
    ("How tall to get on Wodan and blue fire?", "ride-87-requirements ride-93-requirements"),
    ("Which areas are Silver Star, Voltron and WODAN in?", "ride-70-profile ride-86-profile ride-87-profile"),
    ("Are Atlantica and Tirol Log Flume open in December?", "ride-6-season ride-79-season"),
    ("Will Euro-Mir still be operating in summer 2027?", "mir-retirement"),
    ("How long does Poppy Towers last?", "ride-61-profile"),
    ("How tall for Voltronn?", "ride-86-requirements"),
    ("Where is Silverstar located?", "ride-70-profile"),
    ("Can I use VirtualLine for Wodan?", "virtual-rides"),
    ("Can we move our VirtualLine slot?", "virtual-limits"),
    ("Where do we leave bags and suitcases during rides?", "tips-lockers"),
    ("Where can I hire a wheelchair?", "access-wheelchair"),
    ("Which bus do we catch from Ringsheim?", "rail-train"),
    ("Do I need a parking ticket for my bike?", "arrival-bike"),
    ("How do I recharge my electric car?", "arrival-ev"),
    ("What should I do about a missing phone?", "tips-lost"),
    ("Does the park have a kennel?", "tips-dogs"),
    ("Any vegan lunch ideas?", "dining-food"),
    ("Can we hire a stroller?", "family-pushchairs"),
    ("Is blue fire accessible to wheelchair users?", "wheel-lift"),
    ("When does the park open in July 2027?", "hours-summer"),
    ("Where are the picnic spots?", "tips-picnic"),
    ("How does swapping parents with a baby work?", "family-swap"),
    ("How to see today's live waiting times?", "app-live"),
]


def load_cases(filename):
    lines = (ROOT / filename).read_text(encoding="utf-8").splitlines()
    return [line.split("|", 1) for line in lines if line.strip()]


def check():
    search = ParkSearch()
    expected = {d.id: d for d in passages()}
    records = search.store.filter_documents()
    assert len(records) == len(expected)
    for doc in records:
        original = expected[doc.id]
        assert original.content == doc.content and original.meta == doc.meta
        assert len(doc.embedding) == 384 and abs(math.hypot(*doc.embedding) - 1) < 0.001
    rides = [row for row in sources() if row["document"].startswith("ride-")]
    assert len({row["ride_key"] for row in rides}) == 35
    print(f"Verified {len(records)} stored passages and {len(rides)} ride IDs.")
    cases = []
    for ride in rides:
        for topic, phrase in [("profile", "Which area is {} in?"), ("requirements", "How tall must I be for {}?"),
                              ("season", "What seasons is {} open in?"), ("safety", "What is the pregnancy guidance for {}?")]:
            cases.append((phrase.format(ride["title"]), ride["document"] + "-" + topic))
    for q, k in [("", 3), ("   ", 5), ("Voltron", 0), ("Voltron", -2)]:
        try:
            search.search(q, k)
        except ValueError:
            continue
        raise AssertionError("Invalid input accepted")
    results = []
    assert len(search.search("Where are Silver Star, Voltron and Wodan?", 2)) == 2
    sets = {"attractions": cases, "development": CHECKS,
            "paraphrases": load_cases("paraphrases.txt"),
            "additional": load_cases("additional_checks.txt"),
            "fresh": load_cases("fresh_checks.txt")}
    questions = [(name, q, ids) for name, group in sets.items() for q, ids in group]
    assert len(questions) == len(set(q for _, q, _ in questions))
    for name, question, ids in questions:
        needed = set(ids.split())
        assert needed <= expected.keys()
        for mode in ("semantic", "guided"):
            hits = search.search(question, top_k=5, semantic_only=mode == "semantic")
            assert len({d.id for d in hits}) == len(hits) <= 5
            assert all(math.isfinite(d.score) and d.id in expected for d in hits)
            found = [d.id for d in hits]
            if mode == "guided" and found[:3] != [d.id for d in search.search(question, top_k=3)]:
                raise AssertionError(f"Inconsistent ranking for {question}")
            results.append([question, ids, mode, int(needed <= set(found[:3])),
                            int(needed <= set(found)), " ".join(found), name,
                            " ".join(f"{d.score:.5f}" for d in hits)])
    with (ROOT / "retrieval_checks.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["question", "required_passages", "method", "complete_at_3", "complete_at_5",
                         "retrieved_ids", "group", "cosine_scores"])
        writer.writerows(results)
    print("Required passages retrieved together")
    for mode in ("semantic", "guided"):
        subset = [r for r in results if r[2] == mode]
        print(f"{mode:10}  Top 3  {sum(r[3] for r in subset)}/{len(subset)}    Top 5  {sum(r[4] for r in subset)}/{len(subset)}")
    for name in sets:
        group = [r for r in results if r[2] == "guided" and r[6] == name]
        print(f"{name:15} Top 3  {sum(r[3] for r in group)}/{len(group)}    Top 5  {sum(r[4] for r in group)}/{len(group)}")
    return search


if __name__ == "__main__":
    check()
