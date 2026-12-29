"""Evaluate both phrasings against a live /qa service and the original passages."""
import csv
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parent
URL = os.environ.get("PARK_QA_URL", "http://127.0.0.1:8003/qa")
client = build_opener(ProxyHandler({}))


def corpus():
    known = {}
    with (ROOT / "sources.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = row["document"]
            text = (ROOT / "knowledge_base" / (name + ".txt")).read_text(encoding="utf-8")
            chunks = re.split(r"\n\s*\n", text.strip())
            for topic, chunk in zip(row["topics"].split("|"), chunks, strict=True):
                known[f"{name}-{topic}"] = (row["title"], row["url"], " ".join(chunk.split()))
    return known


def ask(question):
    data = json.dumps({"question": question}).encode()
    request = Request(URL, data, {"Content-Type": "application/json"})
    for attempt in range(2):
        try:
            with client.open(request, timeout=160) as response:
                return json.load(response)
        except HTTPError as exc:
            if attempt or exc.code != 503:
                raise
            time.sleep(15)


def assess(case, variant, reply, known):
    needed = set(case["evidence"].split())
    retrieved = reply["retrieved_ids"]
    cited = {s["id"] for s in reply["sources"]}
    labels = set(re.findall(r"\[([^\]]+)\]", reply["answer"]))
    links = all(known.get(s["id"]) == (s["title"], s["url"], s["passage"]) for s in reply["sources"])
    complete = needed <= set(retrieved) if needed else None
    traceable = labels == cited and cited <= set(retrieved) and links
    coverage = needed <= cited if needed else not cited
    return {"case": case["id"], "variant": variant, "question": case[variant],
            "expected": case["expected"], "required_ids": case["evidence"],
            "retrieved_all": complete, "citations_traceable": traceable,
            "citation_coverage": coverage, "model": reply["model"], "answer": reply["answer"],
            "cited_ids": " ".join(s["id"] for s in reply["sources"]),
            "retrieved_ids": " ".join(retrieved)}


def evaluate():
    known = corpus()
    with (ROOT / "questions.psv").open(encoding="utf-8") as f:
        cases = list(csv.DictReader(f, delimiter="|"))
    rows, details = [], []
    for variant in ["question", "paraphrase"]:
        for case in cases:
            assert set(case["evidence"].split()) <= known.keys()
            response = ask(case[variant])
            row = assess(case, variant, response, known)
            rows.append(row)
            details.append({"question": case[variant], **response})
            print(case["id"], variant, row["model"], row["cited_ids"], flush=True)
            time.sleep(3)
    folder = ROOT / "evaluation"
    folder.mkdir(exist_ok=True)
    with (folder / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (folder / "responses.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ["retrieved_all", "citations_traceable", "citation_coverage"]:
        scores = [r[name] for r in rows if r[name] is not None]
        print(name, sum(scores), "/", len(scores))
    print("Review the answers against their expected facts and cited passages.")


if __name__ == "__main__":
    evaluate()
