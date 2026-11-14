import asyncio

from comparsa import pipeline, store

FORM = {"subject": "Database Systems", "course_level": "2nd-year undergraduate",
        "bloom_level": "apply", "material_type": "problem_set", "topic": "normalization"}


def test_create_runs_all_agents_and_persists():
    events = []
    m = asyncio.run(pipeline.create(FORM, "t-001", on_event=lambda k, p: events.append(k)))
    stages = [s.stage for s in m.stages]
    for agent in ["intake", "generator", "pedagogical_reviewer", "ethics_agent", "integrator", "tagger"]:
        assert agent in stages
    assert m.ethics_report.verdict == "revise"
    assert "secretary" not in m.final            # the ethics fix was integrated
    assert m.change_log and m.title
    assert m.brief.bloom_level == "apply"
    assert "draft_token" in events and events[-1] == "done"
    dump = store.export_teacher("t-001")
    assert len(dump["materials"]) == 1 and dump["versions"]


def test_form_overrides_intake_and_invalid_values_fall_back():
    m = asyncio.run(pipeline.create({**FORM, "course_level": "kindergarten", "topic": "joins"}, "t-002"))
    assert m.brief.topic == "joins"
    assert m.brief.course_level == "2nd-year undergraduate"


def test_revision_goes_back_through_both_reviewers():
    m = asyncio.run(pipeline.create(FORM, "t-003"))
    r = asyncio.run(pipeline.revise(m, "Add one more exercise on BCNF."))
    stages = [s.stage for s in r.stages]
    assert r.version == 2
    assert "pedagogical_reviewer" in stages and "ethics_agent" in stages
    assert stages.count("integrator") == 2       # request + fixes


def test_docx_export(tmp_path):
    from comparsa import export
    m = asyncio.run(pipeline.create(FORM, "t-004"))
    out = export.to_docx(m, tmp_path / "m.docx")
    import docx
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "Normalizing" in text and "Learning outcomes" in text


def test_empty_integrator_output_falls_back_to_the_draft(monkeypatch):
    from comparsa import agents
    monkeypatch.setattr(agents, "MOCK_FINAL", "### CHANGE LOG\n- nothing to change")
    m = asyncio.run(pipeline.create(FORM, "t-002"))
    assert m.final.strip() and m.final == m.draft
    assert "no text" in m.change_log[0]
