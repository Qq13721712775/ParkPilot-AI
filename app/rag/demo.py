"""Inspect a saved Chroma index and run a multi-attraction search."""
from index_park import passages, sources
from retrieve import ParkSearch


def main():
    search = ParkSearch()
    documents = sources()
    rides = [d for d in documents if d["document"].startswith("ride-")]
    chunks = search.store.filter_documents()
    expected = {d.id: d.content for d in passages()}
    assert expected == {d.id: d.content for d in chunks}
    dimensions = {len(d.embedding) for d in chunks}
    assert dimensions == {384}
    print("Europa-Park | Task 2c | Chroma index")
    print(f"English documents     {len(documents)} ({len(rides)} attractions and {len(documents)-len(rides)} visitor guides)")
    print(f"Indexed passages      {len(chunks)}")
    print(f"Embedding model       all-MiniLM-L6-v2 ({dimensions.pop()} dimensions)")
    print("Index check           All stored passages match the source files")
    question = "Are Atlantica, Fjord-Rafting and Tirol Log Flume open in December?"
    print(f"\nQuestion   {question}")
    print("Top 3 passages  |  One per named attraction  |  Cosine similarity")
    for rank, doc in enumerate(search.search(question), 1):
        print(f"\n{rank}. {doc.meta['title']}  |  {doc.id}  |  {doc.score:.3f}")
        print(doc.content)
        print(doc.meta["url"])


if __name__ == "__main__":
    main()
