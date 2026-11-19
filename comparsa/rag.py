"""Retrieval-augmented generation over each subject's own documents.

Each (teacher, subject) pair has its own collection under ``<data_dir>/subjects/``:

* ``chunks.jsonl`` - one record per chunk (doc_id, filename, position, text, sha256)
* ``index.npz``    - L2-normalized embedding matrix aligned with ``chunks.jsonl``, plus the id of
  the embedding model that produced it. If the configured model changes (e.g. a collection
  built in the mock profile is used with a real model), the collection is re-embedded from the
  stored chunk texts the next time it is used.

A plain NumPy index keeps the system dependency-free and fully inspectable; collections of a
few thousand chunks are searched in milliseconds.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from . import llm, settings, store

SUPPORTED = {".txt", ".md", ".pdf", ".docx"}


_slug = store.subject_key


def collection_dir(teacher_id: str, subject: str) -> Path:
    d = settings.get().index_dir / _slug(teacher_id) / _slug(subject)
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ text extraction
def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="replace")
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    if ext == ".docx":
        import docx

        return "\n\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    raise ValueError(f"Unsupported file type '{ext}'. Supported: {sorted(SUPPORTED)}")


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Split on paragraph boundaries into chunks of roughly ``size`` characters."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        while len(para) > size:  # very long paragraph: hard split
            chunks.append(para[:size])
            para = para[size - overlap:]
        if len(current) + len(para) + 2 <= size:
            current = f"{current}\n\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap:] if overlap and current else ""
            current = f"{tail}\n\n{para}" if tail else para
    if current:
        chunks.append(current)
    return chunks


# ------------------------------------------------------------------ collection I/O
def embedding_model_id() -> str:
    """Identifier of the embedding model in use; vectors of different models are not comparable."""
    cfg = settings.get()
    # "@mean": vectors from mean pooling (the pooling multilingual-e5 was trained with); the
    # suffix makes indexes built with another pooling be re-embedded
    return "mock-hashed-256" if cfg.mock or cfg.embeddings is None else f"{cfg.embeddings.model}@mean"


def _load_raw(d: Path) -> tuple[list[dict[str, Any]], np.ndarray, str]:
    chunks_path, index_path = d / "chunks.jsonl", d / "index.npz"
    if not chunks_path.exists() or not index_path.exists():
        return [], np.zeros((0, 0), dtype=np.float32), ""
    records = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines() if line]
    data = np.load(index_path)
    vectors = data["vectors"]
    model = str(data["model"]) if "model" in data.files else ""
    if len(records) != vectors.shape[0]:
        raise RuntimeError(f"Corrupt collection in {d}: chunks and vectors are misaligned.")
    return records, vectors, model


async def _load(d: Path) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Load a collection, re-embedding it first if it was built with another embedding model."""
    records, vectors, model = _load_raw(d)
    current = embedding_model_id()
    if records and model != current:
        texts = [f"passage: {r['text']}" for r in records]
        batches = [texts[i:i + 64] for i in range(0, len(texts), 64)]
        vectors = _normalize([v for b in batches for v in await llm.embed(b)])
        _save(d, records, vectors)
    return records, vectors


def _save(d: Path, records: list[dict[str, Any]], vectors: np.ndarray) -> None:
    (d / "chunks.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
    )
    np.savez(d / "index.npz", vectors=vectors.astype(np.float32), model=np.array(embedding_model_id()))


def _normalize(vectors: list[list[float]]) -> np.ndarray:
    m = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


# ------------------------------------------------------------------ public API
class DuplicateDocument(ValueError):
    """The subject already holds a document with exactly the same text."""

    def __init__(self, filename: str, existing: str):
        super().__init__(f"same text as '{existing}', already in this subject")
        self.filename, self.existing = filename, existing


async def ingest(teacher_id: str, subject: str, path: str | Path, filename: str | None = None) -> int:
    """Add one document to a subject collection. Returns the number of chunks.

    Documents are identified by their text: a file whose text is already in the subject is not
    added again (``DuplicateDocument``), even under another name."""
    path = Path(path)
    filename = filename or path.name
    text = extract_text(path)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    doc_id = sha[:12]

    cfg = settings.get().rag
    pieces = chunk_text(text, int(cfg.get("chunk_chars", 1200)), int(cfg.get("chunk_overlap", 150)))
    if not pieces:
        raise ValueError(f"No extractable text in '{filename}'.")

    d = collection_dir(teacher_id, subject)
    records, vectors = await _load(d)
    same = next((r["filename"] for r in records if r["doc_id"] == doc_id), None)
    if same is not None:
        raise DuplicateDocument(filename, same)
    keep = [i for i, r in enumerate(records) if r["doc_id"] != doc_id]
    records = [records[i] for i in keep]
    vectors = vectors[keep] if len(keep) else np.zeros((0, 0), dtype=np.float32)

    # e5-style prefixes help instruction-tuned embedding models; harmless for others
    new_vectors = _normalize(await llm.embed([f"passage: {p}" for p in pieces]))
    new_records = [
        {"doc_id": doc_id, "filename": filename, "position": i, "text": p,
         "sha256": hashlib.sha256(p.encode()).hexdigest()}
        for i, p in enumerate(pieces)
    ]
    vectors = new_vectors if vectors.size == 0 else np.vstack([vectors, new_vectors])
    _save(d, records + new_records, vectors)
    store.add_subject(teacher_id, _slug(subject), subject)
    store.record_document(teacher_id, _slug(subject), doc_id, filename, sha, len(pieces))
    return len(pieces)


def remove(teacher_id: str, subject: str, doc_id: str) -> None:
    d = collection_dir(teacher_id, subject)
    records, vectors, model = _load_raw(d)
    keep = [i for i, r in enumerate(records) if r["doc_id"] != doc_id]
    vectors = vectors[keep] if keep else np.zeros((0, 0), dtype=np.float32)
    (d / "chunks.jsonl").write_text(
        "".join(json.dumps(records[i], ensure_ascii=False) + "\n" for i in keep), encoding="utf-8")
    np.savez(d / "index.npz", vectors=vectors.astype(np.float32), model=np.array(model))
    store.delete_document(teacher_id, _slug(subject), doc_id)


async def retrieve(teacher_id: str, subject: str, query: str, top_k: int | None = None) -> dict[str, Any]:
    """Return the top-k chunks for ``query`` plus a trace for reproducibility."""
    top_k = int(top_k or settings.get().rag.get("top_k", 3))
    records, vectors = await _load(collection_dir(teacher_id, subject))
    trace: dict[str, Any] = {"subject": subject, "query": query, "top_k": top_k, "hits": []}
    if not records:
        trace["context"] = ""
        return trace
    q = _normalize(await llm.embed([f"query: {query}"]))[0]
    scores = vectors @ q
    order = np.argsort(-scores)[:top_k]
    hits = [
        {"rank": r + 1, "score": round(float(scores[i]), 4), "filename": records[i]["filename"],
         "position": records[i]["position"], "chunk_sha256": records[i]["sha256"],
         "text": records[i]["text"]}
        for r, i in enumerate(order)
    ]
    trace["hits"] = [{k: v for k, v in h.items() if k != "text"} for h in hits]
    trace["context"] = "\n\n".join(f"[{h['filename']} §{h['position']}]\n{h['text']}" for h in hits)
    return trace


def erase_teacher(teacher_id: str) -> None:
    """Delete every document index of one teacher (part of the right to erasure)."""
    shutil.rmtree(settings.get().index_dir / _slug(teacher_id), ignore_errors=True)


def build_query(brief) -> str:
    bloom = f" at the '{brief.bloom_level}' Bloom level" if brief.bloom_level else ""
    return (
        f"{brief.material_type.replace('_', ' ')} for {brief.course_level} {brief.subject}{bloom}. "
        f"Topic: {brief.topic or 'general'}. {brief.constraints} {brief.teacher_notes}"
    ).strip()
