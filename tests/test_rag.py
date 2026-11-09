import asyncio
from pathlib import Path

from comparsa import rag, store

DOC = Path(__file__).resolve().parents[1] / "examples/corpus/software-systems-design/design-patterns-notes.md"


def test_ingest_retrieve_remove():
    n = asyncio.run(rag.ingest("t-1", "Software Systems Design", DOC))
    assert n >= 1
    trace = asyncio.run(rag.retrieve("t-1", "Software Systems Design", "Strategy versus State pattern"))
    assert trace["hits"] and "Strategy" in trace["context"]
    docs = store.list_documents("t-1", "software-systems-design")
    assert len(docs) == 1
    rag.remove("t-1", "Software Systems Design", docs[0]["doc_id"])
    assert asyncio.run(rag.retrieve("t-1", "Software Systems Design", "Strategy"))["hits"] == []


def test_collections_are_isolated_per_teacher_and_subject():
    asyncio.run(rag.ingest("t-1", "Software Systems Design", DOC))
    assert asyncio.run(rag.retrieve("t-2", "Software Systems Design", "Observer"))["hits"] == []
    assert asyncio.run(rag.retrieve("t-1", "Databases", "Observer"))["hits"] == []


def test_reingesting_same_document_does_not_duplicate():
    a = asyncio.run(rag.ingest("t-1", "SSD", DOC))
    asyncio.run(rag.ingest("t-1", "SSD", DOC))
    records, _ = rag._load(rag.collection_dir("t-1", "SSD"))
    assert len(records) == a


def test_chunking_respects_size():
    text = "\n\n".join("word " * 100 for _ in range(10))
    chunks = rag.chunk_text(text, size=600, overlap=50)
    assert all(len(c) <= 700 for c in chunks) and len(chunks) > 1
