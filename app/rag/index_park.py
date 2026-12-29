"""Build the persistent Europa-Park passage index from reviewed English notes."""
import csv
import hashlib
import os
from pathlib import Path

os.environ.setdefault("HAYSTACK_TELEMETRY_ENABLED", "false")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
from haystack import Document, Pipeline
from haystack.components.converters import TextFileToDocument
from haystack.components.preprocessors import DocumentSplitter
from haystack.components.writers import DocumentWriter
from haystack.document_stores.types import DuplicatePolicy
from haystack_integrations.components.embedders.sentence_transformers import SentenceTransformersDocumentEmbedder
from haystack_integrations.document_stores.chroma import ChromaDocumentStore

ROOT = Path(__file__).resolve().parent
MODEL = os.getenv("EP_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
REVISION = None if Path(MODEL).is_dir() else "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DB = os.getenv("EP_CHROMA", str(ROOT / "chroma_db"))


def open_store():
    return ChromaDocumentStore(collection_name="europa_park", persist_path=DB,
                               distance_function="cosine", client_settings={"anonymized_telemetry": False})


def sources():
    with (ROOT / "sources.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def passages():
    """Keep related conditions together. Use stable IDs for references and updates."""
    converter = TextFileToDocument()
    splitter = DocumentSplitter(split_by="passage", split_length=1, split_overlap=0)
    chunks = []
    seen = set()
    for source in sources():
        name = source["document"]
        path = ROOT / "knowledge_base" / (name + ".txt")
        text = path.read_text(encoding="utf-8")
        if hashlib.sha256(text.encode()).hexdigest() != source["text_sha256"]:
            raise ValueError(f"Review changed source and update its digest: {name}")
        docs = converter.run(sources=[path])["documents"]
        parts = splitter.run(documents=docs)["documents"]
        lines = [" ".join(doc.content.split()) for doc in parts if doc.content.strip()]
        for topic, passage in zip(source["topics"].split("|"), lines, strict=True):
            if passage.casefold() in seen:
                raise ValueError(f"Duplicate passage in {name}")
            seen.add(passage.casefold())
            meta = {k: source[k] for k in ("document", "title", "url", "checked")}
            meta.update(topic=topic, ride_key=int(source["ride_key"] or 0))
            chunks.append(Document(id=f"{name}-{topic}", content=passage, meta=meta))
    if not chunks or len({d.id for d in chunks}) != len(chunks):
        raise ValueError("Expected non-empty passages with unique citation IDs")
    return chunks


def build():
    chunks = passages()
    store = open_store()
    embedder = SentenceTransformersDocumentEmbedder(model=MODEL, revision=REVISION,
                                                    normalize_embeddings=True, progress_bar=False)
    pipeline = Pipeline()
    pipeline.add_component("embedder", embedder)
    pipeline.add_component("writer", DocumentWriter(document_store=store, policy=DuplicatePolicy.OVERWRITE))
    pipeline.connect("embedder.documents", "writer.documents")
    pipeline.run({"embedder": {"documents": chunks}})
    expected = {d.id for d in chunks}
    stale = [d.id for d in store.filter_documents() if d.id not in expected]
    if stale:
        store.delete_documents(stale)
    stored = store.filter_documents()
    if {d.id for d in stored} != expected or any(len(d.embedding) != 384 for d in stored):
        raise RuntimeError("Index verification failed")
    rides = {d.meta["ride_key"] for d in stored} - {0}
    print("Europa-Park | Knowledge base")
    print(f"Attractions                  {len(rides):>4}")
    print(f"English source documents      {len(sources()):>3}")
    print(f"Passages stored in Chroma     {len(stored):>3}")
    print("Embedding model               all-MiniLM-L6-v2")
    print("Embedding dimensions          384")
    print("Distance metric               Cosine")
    print("Index verification            Passed")


if __name__ == "__main__":
    build()
