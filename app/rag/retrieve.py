"""Search reviewed passages. Results are evidence candidates, not generated answers."""
import argparse
import difflib
import re
import unicodedata
from collections import Counter

from index_park import MODEL, REVISION, Pipeline, open_store, sources
from haystack_integrations.components.embedders.sentence_transformers import SentenceTransformersTextEmbedder
from haystack_integrations.components.retrievers.chroma import ChromaEmbeddingRetriever


def normalise(text):
    text = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def ride_names():
    names = {}
    for row in sources():
        if row["document"].startswith("ride-"):
            for name in [row["title"], *row["aliases"].split("|")]:
                if name:
                    names[normalise(name)] = int(row["ride_key"])
    return names


NAMES = ride_names()
NAMES["log flume"] = NAMES["tirol"]
TERMS = {
    "requirements": r"\b(tall|cm|centimetres?|old|heights?|ages?|requirements?|accompanied|alone|shorter|adult|big enough|kids?|children|child|young)\b|\d\s*(cm|m)\b",
    "season": r"\b(seasonal|seasons?|winter|december|christmas|january|halloween|hallowinter|summer|operating|open|closed|running)\b",
    "safety": r"\b(pregnan\w*|effects|test seat|darkness|restraint|flashing)\b",
    "profile": r"\b(where|areas?|lands?|zones?|themed|countries|country|find|location\w*|duration|long|experience\w*|like|minute\w*|fast|speed|inversions?|upside down)\b",
}

# Alternative English terms used by visitors. These expand the search, never the source text.
VOCABULARY = {
    r"drop(?:ping|ped)? (?:\w+ )?off|pick(?:ing)? (?:\w+ )?up": "passenger drop-off pick-up parking",
    r"lost|misplaced|left (?:my|our)|forgot (?:my|our)": "lost property report missing item",
    r"bus|trains?|railway|train station|station.{0,20}get off|without a car": "train railway station bus to Europa-Park",
    r"rails?|looping|tracks?": "roller coaster rails",
    r"food|lunch|dinner|meals?|eat": "restaurant dining food",
    r"bags?|suitcases?|backpacks?|rucksacks?|lockers?|luggage|baggage": "locker luggage storage",
    r"prams?|pushchairs?|strollers?|buggies|buggy": "pushchair stroller hire",
    r"wheelchairs?": "wheelchair access",
    r"rent|hire|borrow": "rental",
    r"swap|baby switch|take turns": "Baby Switch parents take turns child pass",
    r"virtual ?line|virtual queue": "VirtualLine",
    r"by (?:my|your|them)sel(?:f|ves)|solo|single riders?|on my own|separate (?:line|queue)": "Single Rider list participating rides",
    r"atm|withdraw|cashpoints?": "cash machines",
    r"rides?|attractions?|shows?": "attractions",
    r"open|hours|gates|closing": "Europa-Park opening hours",
}


def expand(question):
    words = normalise(question)
    terms = [v for pattern, v in VOCABULARY.items() if re.search(r"\b(?:" + pattern + r")\b", words)]
    if "attractions" in terms and "Europa-Park opening hours" in terms:
        terms.remove("Europa-Park opening hours")
        terms.append("individual attractions operate different hours from the park")
    if re.search(r"\b(april|june|july|august|in may|may \d+)\b", words) and "opening hours" in " ".join(terms):
        terms.append("summer season")
    return " ".join([question, *terms])


def mentioned_rides(question):
    """Match whole names. Allow one small typo in a distinctive long name."""
    words = normalise(question).split()
    found = []
    for i, word in enumerate(words):
        matches = [names for names in NAMES if words[i:i+len(names.split())] == names.split()]
        if matches:
            found.append(NAMES[max(matches, key=len)])
        elif len(word) >= 7:
            close = difflib.get_close_matches(word, [n for n in NAMES if " " not in n], 1, cutoff=0.85)
            if close:
                found.append(NAMES[close[0]])
    return list(dict.fromkeys(found))


def rerank(docs, question, rides):
    """Use subject and topic as tie-breakers. Preserve the original cosine score."""
    words = normalise(question)
    topics = {name for name, pattern in TERMS.items() if re.search(pattern, words)}
    aliases = [name for name, key in NAMES.items() if key in rides]

    def priority(doc):
        score = doc.score
        body = " " + normalise(doc.content) + " "
        if doc.meta["document"].startswith("ride-") and doc.meta["topic"] in topics:
            score += 0.22
        if not doc.meta["ride_key"] and any(" " + name + " " in body for name in aliases):
            score += 0.12
        return score

    return sorted(docs, key=priority, reverse=True)


class ParkSearch:
    def __init__(self):
        self.store = open_store()
        if not self.store.count_documents():
            raise RuntimeError("Run index_park.py to build the knowledge base first.")
        self.words = {d.id: set(normalise(d.content).split()) for d in self.store.filter_documents()}
        self.frequency = Counter(word for terms in self.words.values() for word in terms)
        self.encoder = SentenceTransformersTextEmbedder(model=MODEL, revision=REVISION,
                                                        normalize_embeddings=True, progress_bar=False)
        self.retriever = ChromaEmbeddingRetriever(document_store=self.store, top_k=3)
        self.pipeline = Pipeline()
        self.pipeline.add_component("text_embedder", self.encoder)
        self.pipeline.add_component("retriever", self.retriever)
        self.pipeline.connect("text_embedder.embedding", "retriever.query_embedding")

    def search(self, question, top_k=3, *, semantic_only=False):
        if not isinstance(question, str) or not question.strip():
            raise ValueError("Enter a question.")
        if type(top_k) is not int or not 1 <= top_k <= 40:
            raise ValueError("Choose between 1 and 40 passages.")
        question = question.strip()
        rides = [] if semantic_only else mentioned_rides(question)
        if not semantic_only and not rides:
            clauses = re.split(r"\s+(?:and|also|plus)\s+|[?;]", question, flags=re.I)
            clauses = [s for s in clauses if len(s.split()) >= 3]
            if len(clauses) > 1:
                groups = [self.search(s, top_k) for s in clauses[:3]]
                unique = {}
                for row in zip(*groups):
                    for doc in row:
                        unique.setdefault(doc.id, doc)
                return list(unique.values())[:top_k]
        query = question if semantic_only or rides else expand(question)
        result = self.pipeline.run({"text_embedder": {"text": query},
                                    "retriever": {"top_k": top_k if semantic_only else max(12, top_k)}},
                                   include_outputs_from={"text_embedder"})
        ranked = result["retriever"]["documents"]
        if semantic_only:
            return ranked
        if not rides:
            # Distinctive terms such as dietary needs can separate very similar guides.
            terms = {t for t in normalise(query).split() if len(t) >= 4 and self.frequency[t] <= 6}

            def priority(doc):
                return doc.score + 0.08 * len(terms & self.words[doc.id])

            return sorted(ranked, key=priority, reverse=True)[:top_k]
        vector = result["text_embedder"]["embedding"]
        # Reserve one result per named ride so that a comparison covers each subject.
        first = []
        candidates = {d.id: d for d in ranked if d.meta["ride_key"] in [0, *rides]}
        for ride in rides:
            where = {"field": "meta.ride_key", "operator": "==", "value": ride}
            hits = self.retriever.run(query_embedding=vector, filters=where, top_k=6)["documents"]
            if hits:
                first.append(rerank(hits, question, rides)[0])
                candidates.update({d.id: d for d in hits})
        chosen = {d.id for d in first}
        rest = rerank([d for d in candidates.values() if d.id not in chosen], question, rides)
        if len(rides) == 1:
            return rerank(first + rest, question, rides)[:top_k]
        return (rerank(first, question, rides) + rest)[:top_k]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args()
    matches = ParkSearch().search(args.question, args.k)
    print(f"Question   {args.question}")
    print("Cosine similarity is shown for each match. Coverage can change the order.")
    for rank, doc in enumerate(matches, 1):
        print(f"\n{rank}. {doc.meta['title']}  |  {doc.id}  |  {doc.score:.3f}")
        print(doc.content)
        print(doc.meta["url"])
