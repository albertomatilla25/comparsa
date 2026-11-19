import asyncio

import pytest

gr = pytest.importorskip("gradio")
from comparsa import store, ui  # noqa: E402
from comparsa.schemas import Material  # noqa: E402


def _collect(agen):
    async def run():
        return [x async for x in agen]
    return asyncio.run(run())


def test_build_and_sign_in_rules():
    assert ui.build() is not None
    with pytest.raises(gr.Error):
        ui.sign_in("x", True)                 # too short
    with pytest.raises(gr.Error):
        ui.sign_in("lecturer-1", False)       # notice not accepted
    out = ui.sign_in("lecturer-1", True)
    assert out[0] == "lecturer-1" and store.ensure_teacher("lecturer-1")["notice_accepted_at"]
    ui.sign_in("lecturer-1", False)           # accepted once is enough


def test_create_accept_feedback_cycle():
    ui.sign_in("lecturer-2", True)
    updates = _collect(ui.create("lecturer-2", "Database Systems", "2nd-year undergraduate",
                                 "problem_set", "apply", "normalization", "English", 60, "", ""))
    m = updates[-1][3]
    assert isinstance(m, Material) and m.final
    assert len(updates) > 3                   # streamed intermediate states
    m, final, files, *_ = ui.accept(m, m.final + "\n\nExtra line by the teacher.")
    assert "Extra line" in final and any(f.endswith(".docx") for f in files)
    asyncio.run(ui.send_feedback(m, "Yes", "More worked examples", ""))
    assert store.pending_feedback("lecturer-2", "database-systems")


def test_erase_from_settings():
    ui.sign_in("lecturer-3", True)
    with pytest.raises(gr.Error):
        ui.erase_data("lecturer-3", False)
    ui.erase_data("lecturer-3", True)
    assert store.export_teacher("lecturer-3")["teachers"] == []


def test_upload_without_subject_gives_message_not_error():
    store.ensure_teacher("t1")
    msg, *rest = asyncio.run(ui.add_documents("t1", "", ["README.md"]))
    assert "New subject" in msg


def test_upload_reports_unreadable_file(tmp_path):
    store.ensure_teacher("t1")
    empty = tmp_path / "empty.md"
    empty.write_text("   ")
    msg, *rest = asyncio.run(ui.add_documents("t1", "Software Systems Design", [str(empty)]))
    assert "Not added" in msg and "empty.md" in msg


def test_create_requires_topic():
    async def first():
        gen = ui.create("t1", "Software Systems Design", "2nd-year undergraduate", "problem_set",
                        "", "  ", "English", 60, "", "")
        out = [x async for x in gen]
        return out
    out = asyncio.run(first())
    assert len(out) == 1 and "topic" in out[0][0]


def test_pipeline_error_is_reported_not_hung(monkeypatch):
    import gradio as gr
    from comparsa import pipeline

    async def boom(form, teacher, on_event=None):
        on_event("stage", "intake")
        raise ConnectionError("model server unreachable")

    monkeypatch.setattr(pipeline, "create", boom)

    async def run():
        gen = ui.create("t1", "Software Systems Design", "2nd-year undergraduate", "problem_set",
                        "", "Strategy pattern", "English", 60, "", "")
        return [x async for x in gen]

    with pytest.raises(gr.Error) as exc:
        asyncio.run(asyncio.wait_for(run(), timeout=10))
    assert "unreachable" in str(exc.value)


def test_new_subject_field_needs_no_enter(tmp_path):
    store.ensure_teacher("t2")
    doc = tmp_path / "notes.md"
    doc.write_text("Normal forms reduce redundancy. " * 20)
    out = asyncio.run(ui.add_documents("t2", None, [str(doc)], "Database Systems"))
    assert "Added notes.md" in out[0]
    assert "Database Systems" in ui._subjects("t2")


def test_form_hint_lists_what_is_missing():
    assert "Sign in" in ui.check_form("", "A", "", "t")
    both = ui.check_form("t1", None, "", "")
    assert "Subject" in both and "Topic" in both
    assert "Topic" in ui.check_form("t1", "Databases", "", " ") and "Subject" not in ui.check_form("t1", "Databases", "", " ")
    assert ui.check_form("t1", None, "New one", "normalization") == ""


def test_duplicate_text_is_reported_not_silently_replaced(tmp_path):
    store.ensure_teacher("t3")
    a = tmp_path / "Unit-3.md"; a.write_text("Normal forms reduce redundancy. " * 30)
    b = tmp_path / "Unit-4.md"; b.write_text("Normal forms reduce redundancy. " * 30)   # same text
    c = tmp_path / "Unit-5.md"; c.write_text("Design patterns decouple components. " * 30)
    out = asyncio.run(ui.add_documents("t3", None, [str(a), str(b), str(c)], "Dup"))
    assert "Added Unit-3.md" in out[0] and "Unit-5.md" in out[0]
    assert "Unit-4.md (same text as Unit-3.md)" in out[0]
    assert "Unit-3.md" in out[1] and "Unit-5.md" in out[1] and out[1].count("<tr>") == 3   # header + 2
