"""Orchestrator.

``create``  : form -> intake -> [subject RAG + teacher memory] -> generator
              -> (pedagogical reviewer || ethics agent) -> integrator -> tagger
``revise``  : teacher request -> integrator -> (pedagogical reviewer || ethics agent)
              -> integrator (only if a review is actionable)
``feedback``: rating -> memory (consolidated by the memory curator)

The two reviews always run concurrently on the same text, so the ethics review adds no
wall-clock time when the reviewers are served by separate model instances.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Callable, Optional

from . import agents, llm, memory, rag, settings, store
from .schemas import (
    Brief, EthicsReport, Feedback, Material, PedagogicalReport, StageRecord,
)

EventFn = Optional[Callable[[str, object], None]]


async def _call(m: Material, stage: str, system: str, user: str, *, json_schema=None,
                stream=False, on_token=None, mock_reply=None, attempt: str = "") -> str:
    cfg = settings.get()
    spec = cfg.agents[stage]
    model = "mock" if cfg.mock else cfg.endpoint_for(stage).model
    seed = llm.stage_seed(m.material_id, m.version, stage, attempt)
    try:
        text, metrics = await llm.chat(stage, system, user, seed=seed, json_schema=json_schema,
                                       stream=stream, on_token=on_token, mock_reply=mock_reply)
    except Exception as err:
        m.stages.append(StageRecord(stage=stage, model=model, seed=seed,
                                    temperature=spec.temperature, ok=False, error=str(err)))
        raise
    m.stages.append(StageRecord(
        stage=stage, model=model, seed=seed, temperature=spec.temperature,
        prompt_tokens=metrics.get("prompt_tokens", 0),
        completion_tokens=metrics.get("completion_tokens", 0),
        latency_s=metrics.get("latency_s", 0.0), ttft_s=metrics.get("ttft_s"),
    ))
    return text


def _report(cls, text: str, note_field: str):
    try:
        return cls.model_validate(llm.parse_json_lenient(text))
    except Exception as err:  # noqa: BLE001 - an unparsable review must not break the flow
        rep = cls()
        setattr(rep, note_field, f"[parse error] {type(err).__name__}: {err}")
        return rep


def _brief(fields: dict) -> Brief:
    cfg = settings.get()
    clean = {k: v for k, v in fields.items() if k in Brief.model_fields and v not in (None, "")}
    if clean.get("course_level") not in cfg.course_levels:
        clean.pop("course_level", None)
    if clean.get("material_type") not in cfg.material_types:
        clean.pop("material_type", None)
    if clean.get("bloom_level") not in cfg.bloom_levels:
        clean.pop("bloom_level", None)
    try:
        return Brief(**clean)
    except Exception:  # noqa: BLE001
        return Brief()


async def _reviews(m: Material, text: str, attempt: str) -> tuple[PedagogicalReport, EthicsReport]:
    async def pedagogical():
        s, u, sch = agents.pedagogical_messages(m.brief, text)
        out = await _call(m, "pedagogical_reviewer", s, u, json_schema=sch,
                          mock_reply=agents.MOCK_PEDAGOGICAL, attempt=attempt)
        return _report(PedagogicalReport, out, "overall_comment")

    async def ethics():
        s, u, sch = agents.ethics_messages(m.brief, text)
        out = await _call(m, "ethics_agent", s, u, json_schema=sch,
                          mock_reply=agents.MOCK_ETHICS, attempt=attempt)
        return _report(EthicsReport, out, "summary")

    return await asyncio.gather(pedagogical(), ethics())


async def create(form: dict, teacher_id: str, *, on_event: EventFn = None,
                 persist: bool = True) -> Material:
    """Create a new material from the teacher's form."""
    emit = on_event or (lambda *_: None)
    t0 = time.perf_counter()
    if not str(form.get("topic") or "").strip():
        raise ValueError("A topic is required.")
    store.ensure_teacher(teacher_id)
    provided = {k: v for k, v in form.items() if k in Brief.model_fields and v not in (None, "")}
    m = Material(material_id=uuid.uuid4().hex[:12], teacher_id=teacher_id, brief=_brief(provided))

    # 1) intake
    emit("stage", "intake")
    s, u, sch = agents.intake_messages(provided, Brief())
    out = await _call(m, "intake", s, u, json_schema=sch, mock_reply=agents.MOCK_INTAKE)
    try:
        parsed = llm.parse_json_lenient(out)
    except Exception:  # noqa: BLE001
        parsed = {}
    m.brief = _brief({**parsed, **provided})  # the form always wins
    subject = m.brief.subject
    store.add_subject(teacher_id, store.subject_key(subject), subject)

    # 2) context: subject documents + teacher memory
    emit("stage", "context")
    trace, prefs = await asyncio.gather(
        rag.retrieve(teacher_id, subject, rag.build_query(m.brief)),
        asyncio.to_thread(memory.preferences_for, teacher_id, subject),
    )
    m.rag_trace = {k: v for k, v in trace.items() if k != "context"}
    m.memory_used = [p.text for p in prefs]

    # 3) draft
    emit("stage", "generator")
    s, u = agents.generator_messages(m.brief, trace.get("context", ""), prefs)
    m.draft = (await _call(m, "generator", s, u, stream=True,
                           on_token=lambda t: emit("draft_token", t),
                           mock_reply=agents.MOCK_DRAFT)).strip()
    emit("draft", m.draft)

    # 4) parallel reviews
    emit("stage", "reviews")
    m.pedagogical_report, m.ethics_report = await _reviews(m, m.draft, "initial")
    emit("reviews", (m.pedagogical_report, m.ethics_report))

    # 5) integration
    emit("stage", "integrator")
    s, u = agents.integrator_messages(m.brief, m.draft, m.pedagogical_report, m.ethics_report,
                                      preferences=prefs)
    out = await _call(m, "integrator", s, u, stream=True,
                      on_token=lambda t: emit("final_token", t), mock_reply=agents.MOCK_FINAL)
    m.final, m.change_log = agents.split_change_log(out)
    if not m.final.strip():
        # the integrator returned no material (e.g. only a change log): never show an empty sheet
        m.final = m.draft
        m.change_log = ["The integrator returned no text; the reviewed draft is shown unchanged."] + m.change_log

    # 6) title (best effort)
    try:
        s, u = agents.tagger_messages(m.final or m.draft)
        m.title = (await _call(m, "tagger", s, u, mock_reply=agents.MOCK_TITLE)).strip().splitlines()[0][:80]
    except Exception:  # noqa: BLE001
        m.title = f"{m.brief.material_type.replace('_', ' ')}: {m.brief.topic}"[:80]

    m.wall_s = time.perf_counter() - t0
    if persist:
        store.save_material(m, source="ai")
    emit("done", m)
    return m


async def revise(prev: Material, teacher_request: str, *, on_event: EventFn = None,
                 persist: bool = True) -> Material:
    """Apply a teacher request; the new version goes back through both reviewers."""
    emit = on_event or (lambda *_: None)
    t0 = time.perf_counter()
    prefs = memory.preferences_for(prev.teacher_id, prev.brief.subject)
    m = prev.model_copy(deep=True, update={
        "version": prev.version + 1, "draft": prev.final, "stages": [], "change_log": [],
        "memory_used": [p.text for p in prefs],
    })

    emit("stage", "integrator")
    s, u = agents.integrator_messages(m.brief, m.draft, None, None, teacher_request=teacher_request,
                                      preferences=prefs)
    out = await _call(m, "integrator", s, u, stream=True, attempt="request",
                      on_token=lambda t: emit("final_token", t), mock_reply=agents.MOCK_FINAL)
    m.final, m.change_log = agents.split_change_log(out)

    emit("stage", "reviews")
    m.pedagogical_report, m.ethics_report = await _reviews(m, m.final, "revision")
    emit("reviews", (m.pedagogical_report, m.ethics_report))

    if m.pedagogical_report.issues or m.ethics_report.actionable:
        emit("stage", "integrator")
        s, u = agents.integrator_messages(m.brief, m.final, m.pedagogical_report, m.ethics_report,
                                          teacher_request=teacher_request)
        out = await _call(m, "integrator", s, u, stream=True, attempt="fix",
                          on_token=lambda t: emit("final_token", t), mock_reply=agents.MOCK_FINAL)
        m.final, extra = agents.split_change_log(out)
        m.change_log += extra

    m.wall_s = time.perf_counter() - t0
    if persist:
        store.save_material(m, source="ai_revision")
    emit("done", m)
    return m


async def feedback(m: Material, liked: bool, improvement: str = "", comment: str = "") -> bool:
    """Store the end-of-material rating. Returns True if the memory was consolidated."""
    store.mark_accepted(m.material_id)
    return await memory.record_feedback(Feedback(
        material_id=m.material_id, teacher_id=m.teacher_id, subject=m.brief.subject,
        liked=liked, improvement=improvement, comment=comment,
    ))
