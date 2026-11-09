"""SQLite persistence.

Personal data is limited to a pseudonymous ``teacher_id`` chosen by the user. Every table that
holds user content is keyed by it, so access, export and erasure requests are single queries.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import settings
from .schemas import Feedback, Material, Preference

SCHEMA = """
CREATE TABLE IF NOT EXISTS teachers(
  teacher_id TEXT PRIMARY KEY, created_at REAL, memory_enabled INTEGER DEFAULT 1,
  notice_accepted_at REAL);
CREATE TABLE IF NOT EXISTS subjects(
  teacher_id TEXT, subject TEXT, display_name TEXT, created_at REAL,
  PRIMARY KEY(teacher_id, subject));
CREATE TABLE IF NOT EXISTS documents(
  teacher_id TEXT, subject TEXT, doc_id TEXT, filename TEXT, sha256 TEXT, chunks INTEGER,
  added_at REAL, PRIMARY KEY(teacher_id, subject, doc_id));
CREATE TABLE IF NOT EXISTS materials(
  material_id TEXT PRIMARY KEY, teacher_id TEXT, subject TEXT, title TEXT, brief_json TEXT,
  trace_json TEXT, created_at REAL, accepted INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS versions(
  material_id TEXT, version INTEGER, source TEXT, content TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS stages(
  material_id TEXT, version INTEGER, stage TEXT, model TEXT, seed INTEGER, temperature REAL,
  prompt_tokens INTEGER, completion_tokens INTEGER, latency_s REAL, ttft_s REAL,
  ok INTEGER, error TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT, material_id TEXT, teacher_id TEXT, subject TEXT,
  liked INTEGER, improvement TEXT, comment TEXT, created_at REAL, consolidated INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS preferences(
  teacher_id TEXT, subject TEXT, position INTEGER, text TEXT, evidence INTEGER, updated_at REAL);
CREATE TABLE IF NOT EXISTS audit(
  teacher_id TEXT, action TEXT, detail TEXT, created_at REAL);
CREATE INDEX IF NOT EXISTS ix_feedback ON feedback(teacher_id, subject, consolidated);
CREATE INDEX IF NOT EXISTS ix_prefs ON preferences(teacher_id, subject);
"""

def subject_key(subject: str) -> str:
    """Canonical id of a subject (used for storage, indexes and memory scope)."""
    return re.sub(r"[^a-z0-9]+", "-", (subject or "").lower()).strip("-") or "general"


USER_TABLES = ["teachers", "subjects", "documents", "materials", "feedback", "preferences", "audit"]


def _path() -> Path:
    p = settings.get().db_path
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(_path())
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def audit(con: sqlite3.Connection, teacher_id: str, action: str, detail: str = "") -> None:
    con.execute("INSERT INTO audit VALUES(?,?,?,?)", (teacher_id, action, detail, time.time()))


# ------------------------------------------------------------------ teachers & subjects
def ensure_teacher(teacher_id: str) -> dict[str, Any]:
    with connect() as con:
        con.execute(
            "INSERT OR IGNORE INTO teachers(teacher_id, created_at) VALUES(?,?)",
            (teacher_id, time.time()),
        )
        row = con.execute("SELECT * FROM teachers WHERE teacher_id=?", (teacher_id,)).fetchone()
        return dict(row)


def accept_notice(teacher_id: str) -> None:
    with connect() as con:
        con.execute("UPDATE teachers SET notice_accepted_at=? WHERE teacher_id=?", (time.time(), teacher_id))
        audit(con, teacher_id, "notice_accepted")


def set_memory_enabled(teacher_id: str, enabled: bool) -> None:
    with connect() as con:
        con.execute("UPDATE teachers SET memory_enabled=? WHERE teacher_id=?", (int(enabled), teacher_id))
        audit(con, teacher_id, "memory_enabled" if enabled else "memory_disabled")


def memory_enabled(teacher_id: str) -> bool:
    with connect() as con:
        row = con.execute("SELECT memory_enabled FROM teachers WHERE teacher_id=?", (teacher_id,)).fetchone()
        return bool(row["memory_enabled"]) if row else True


def add_subject(teacher_id: str, subject: str, display_name: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT OR IGNORE INTO subjects VALUES(?,?,?,?)",
            (teacher_id, subject, display_name, time.time()),
        )


def list_subjects(teacher_id: str) -> list[dict[str, Any]]:
    with connect() as con:
        rows = con.execute(
            "SELECT subject, display_name FROM subjects WHERE teacher_id=? ORDER BY display_name",
            (teacher_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def record_document(teacher_id: str, subject: str, doc_id: str, filename: str, sha: str, chunks: int) -> None:
    with connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?,?,?)",
            (teacher_id, subject, doc_id, filename, sha, chunks, time.time()),
        )
        audit(con, teacher_id, "document_added", f"{subject}/{filename}")


def list_documents(teacher_id: str, subject: str) -> list[dict[str, Any]]:
    with connect() as con:
        rows = con.execute(
            "SELECT doc_id, filename, chunks, added_at FROM documents WHERE teacher_id=? AND subject=?",
            (teacher_id, subject),
        ).fetchall()
        return [dict(r) for r in rows]


def delete_document(teacher_id: str, subject: str, doc_id: str) -> None:
    with connect() as con:
        con.execute(
            "DELETE FROM documents WHERE teacher_id=? AND subject=? AND doc_id=?",
            (teacher_id, subject, doc_id),
        )
        audit(con, teacher_id, "document_deleted", f"{subject}/{doc_id}")


# ------------------------------------------------------------------ materials
def save_material(m: Material, source: str) -> None:
    now = time.time()
    trace = {
        "draft": m.draft,
        "pedagogical_report": m.pedagogical_report.model_dump() if m.pedagogical_report else None,
        "ethics_report": m.ethics_report.model_dump() if m.ethics_report else None,
        "change_log": m.change_log,
        "rag_trace": m.rag_trace,
        "memory_used": m.memory_used,
        "wall_s": m.wall_s,
    }
    with connect() as con:
        con.execute(
            "INSERT INTO materials(material_id, teacher_id, subject, title, brief_json, trace_json, created_at)"
            " VALUES(?,?,?,?,?,?,?) ON CONFLICT(material_id) DO UPDATE SET"
            " title=excluded.title, trace_json=excluded.trace_json",
            (m.material_id, m.teacher_id, m.brief.subject, m.title, m.brief.model_dump_json(),
             json.dumps(trace, ensure_ascii=False), now),
        )
        con.execute(
            "INSERT INTO versions VALUES(?,?,?,?,?)", (m.material_id, m.version, source, m.final, now)
        )
        con.executemany(
            "INSERT INTO stages VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(m.material_id, m.version, s.stage, s.model, s.seed, s.temperature, s.prompt_tokens,
              s.completion_tokens, s.latency_s, s.ttft_s, int(s.ok), s.error, now) for s in m.stages],
        )


def save_teacher_edit(material_id: str, version: int, content: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO versions VALUES(?,?,?,?,?)", (material_id, version, "teacher_edit", content, time.time())
        )


def mark_accepted(material_id: str) -> None:
    with connect() as con:
        con.execute("UPDATE materials SET accepted=1 WHERE material_id=?", (material_id,))


# ------------------------------------------------------------------ feedback & memory
def add_feedback(fb: Feedback) -> int:
    with connect() as con:
        cur = con.execute(
            "INSERT INTO feedback(material_id, teacher_id, subject, liked, improvement, comment, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (fb.material_id, fb.teacher_id, fb.subject, int(fb.liked), fb.improvement, fb.comment, time.time()),
        )
        return int(cur.lastrowid)


def pending_feedback(teacher_id: str, subject: str) -> list[dict[str, Any]]:
    with connect() as con:
        rows = con.execute(
            "SELECT id, liked, improvement, comment FROM feedback"
            " WHERE teacher_id=? AND subject=? AND consolidated=0 ORDER BY id",
            (teacher_id, subject),
        ).fetchall()
        return [dict(r) for r in rows]


def pending_scopes() -> list[tuple[str, str]]:
    """(teacher, subject) pairs with feedback that has not been consolidated yet."""
    with connect() as con:
        rows = con.execute(
            "SELECT DISTINCT f.teacher_id, f.subject FROM feedback f JOIN teachers t"
            " ON t.teacher_id = f.teacher_id WHERE f.consolidated=0 AND t.memory_enabled=1"
        ).fetchall()
        return [(r["teacher_id"], r["subject"]) for r in rows]


def mark_consolidated(ids: list[int]) -> None:
    if not ids:
        return
    with connect() as con:
        con.executemany("UPDATE feedback SET consolidated=1 WHERE id=?", [(i,) for i in ids])


def get_preferences(teacher_id: str, subject: str) -> list[Preference]:
    with connect() as con:
        rows = con.execute(
            "SELECT text, evidence FROM preferences WHERE teacher_id=? AND subject=? ORDER BY position",
            (teacher_id, subject),
        ).fetchall()
        return [Preference(text=r["text"], evidence=r["evidence"]) for r in rows]


def replace_preferences(teacher_id: str, subject: str, prefs: list[Preference], reason: str) -> None:
    now = time.time()
    with connect() as con:
        con.execute("DELETE FROM preferences WHERE teacher_id=? AND subject=?", (teacher_id, subject))
        con.executemany(
            "INSERT INTO preferences VALUES(?,?,?,?,?,?)",
            [(teacher_id, subject, i, p.text, p.evidence, now) for i, p in enumerate(prefs)],
        )
        audit(con, teacher_id, f"memory_{reason}", f"{subject}: {len(prefs)} preferences")


def purge_old_feedback(days: int) -> int:
    cutoff = time.time() - days * 86400
    with connect() as con:
        cur = con.execute("DELETE FROM feedback WHERE created_at < ? AND consolidated=1", (cutoff,))
        return cur.rowcount


# ------------------------------------------------------------------ data subject rights
def export_teacher(teacher_id: str) -> dict[str, Any]:
    """Everything stored about one teacher (right of access / portability)."""
    out: dict[str, Any] = {"teacher_id": teacher_id, "exported_at": time.time()}
    with connect() as con:
        for table in USER_TABLES:
            rows = con.execute(f"SELECT * FROM {table} WHERE teacher_id=?", (teacher_id,)).fetchall()
            out[table] = [dict(r) for r in rows]
        ids = [m["material_id"] for m in out["materials"]]
        for table in ("versions", "stages"):
            out[table] = [
                dict(r) for mid in ids
                for r in con.execute(f"SELECT * FROM {table} WHERE material_id=?", (mid,)).fetchall()
            ]
        audit(con, teacher_id, "export")
    return out


def erase_teacher(teacher_id: str) -> None:
    """Delete every record of one teacher (right to erasure). Only an anonymous audit line stays."""
    with connect() as con:
        ids = [r["material_id"] for r in con.execute(
            "SELECT material_id FROM materials WHERE teacher_id=?", (teacher_id,)).fetchall()]
        for mid in ids:
            con.execute("DELETE FROM versions WHERE material_id=?", (mid,))
            con.execute("DELETE FROM stages WHERE material_id=?", (mid,))
        for table in USER_TABLES:
            con.execute(f"DELETE FROM {table} WHERE teacher_id=?", (teacher_id,))
        con.execute("INSERT INTO audit VALUES(?,?,?,?)", ("<erased>", "erasure", "", time.time()))
