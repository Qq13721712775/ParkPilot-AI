"""Expose the Europa-Park passage search through FastAPI."""
import os
from threading import Lock

from fastapi import HTTPException
from fastapi_offline import FastAPIOffline
from pydantic import BaseModel, ConfigDict, Field

from retrieve import ParkSearch
from answer import answer, context

app = FastAPIOffline(
    title="Europa-Park Visitor Information",
    version="1.0.1",
    description="Search official park information or ask a question with source citations.",
    swagger_ui_parameters={"defaultModelsExpandDepth": -1, "validatorUrl": None},
)
search = ParkSearch()
search_lock = Lock()


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=1000, examples=[
        "Are Atlantica, Fjord-Rafting and Tirol Log Flume open in December?"
    ])


class Query(Question):
    top_k: int = Field(default=3, strict=True, ge=1, le=40)


class Passage(BaseModel):
    id: str
    title: str
    score: float
    passage: str
    url: str


class Answer(BaseModel):
    answer: str
    sources: list[Passage]
    model: str
    retrieved_ids: list[str]


def passages(documents):
    return [
        Passage(id=doc.id, title=doc.meta["title"], score=round(doc.score, 5),
                passage=doc.content, url=doc.meta["url"])
        for doc in documents
    ]


@app.post("/retrieve", operation_id="retrieve", summary="Retrieve park information")
def retrieve(query: Query) -> list[Passage]:
    """Return passages with cosine similarities and official source links.

    Ranking also considers the question topic and coverage of named attractions.
    """
    with search_lock:
        documents = search.search(query.question, top_k=query.top_k)
    return passages(documents)


@app.post("/qa", operation_id="qa", summary="Answer a visitor question with sources")
def qa(query: Question) -> Answer:
    """Generate an English answer from retrieved passages and list the cited evidence."""
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        raise HTTPException(503, "Gemini is not configured. Passage search is still available.")
    with search_lock:
        docs = context(search, query.question)
    try:
        text, cited, model = answer(query.question, docs)
    except ValueError:
        raise HTTPException(502, "The answer could not be verified against the retrieved passages.") from None
    except RuntimeError:
        raise HTTPException(503, "Answer generation is unavailable. Passage search is still available.") from None
    return Answer(answer=text, sources=passages(cited), model=model, retrieved_ids=[d.id for d in docs])

from visitor.api import endpoints
app.include_router(endpoints(search, search_lock))
