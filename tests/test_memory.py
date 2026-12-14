import asyncio

from comparsa import memory, pipeline, store
from comparsa.schemas import Feedback

FORM = {"subject": "Database Systems", "material_type": "problem_set", "topic": "normalization"}


def _fb(teacher, subject="Database Systems", liked=True, text="More worked examples"):
    return Feedback(material_id="m", teacher_id=teacher, subject=subject, liked=liked, improvement=text)


def test_scrub_removes_identifiers():
    s = memory.scrub(
        "Mail me at lecturer@example.com or +1 202 555 0147, "
        "see https://example.com/demo"
    )
    assert s == (
        "Mail me at [email removed] or [number removed], "
        "see [link removed]"
    )


def test_consolidation_after_threshold_and_injection_into_next_material():
    store.ensure_teacher("t-1")
    results = [asyncio.run(memory.record_feedback(_fb("t-1"))) for _ in range(3)]
    assert results == [False, False, True]
    prefs = memory.preferences_for("t-1", "Database Systems")
    assert prefs and store.pending_feedback("t-1", "database-systems") == []
    m = asyncio.run(pipeline.create(FORM, "t-1"))
    assert m.memory_used == [p.text for p in prefs]


def test_memory_is_scoped_per_teacher_and_subject():
    store.ensure_teacher("t-1")
    for _ in range(3):
        asyncio.run(memory.record_feedback(_fb("t-1")))
    assert memory.preferences_for("t-2", "Database Systems") == []
    assert memory.preferences_for("t-1", "Operating Systems") == []


def test_teacher_can_edit_disable_and_forget():
    store.ensure_teacher("t-1")
    memory.edit("t-1", "Database Systems", ["Use SQL examples", ""])
    assert [p.text for p in memory.preferences_for("t-1", "Database Systems")] == ["Use SQL examples"]
    store.set_memory_enabled("t-1", False)
    assert memory.preferences_for("t-1", "Database Systems") == []
    store.set_memory_enabled("t-1", True)
    memory.forget("t-1", "Database Systems")
    assert memory.preferences_for("t-1", "Database Systems") == []


def test_erasure_removes_everything():
    m = asyncio.run(pipeline.create(FORM, "t-9"))
    asyncio.run(pipeline.feedback(m, liked=False, improvement="Shorter scenario"))
    store.erase_teacher("t-9")
    dump = store.export_teacher("t-9")
    assert all(dump[t] == [] for t in ["materials", "feedback", "preferences", "versions", "stages"])
