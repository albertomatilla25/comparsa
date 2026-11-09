"""Teacher memory: feedback in, consolidated preferences out.

Scope is always one teacher in one subject; there is no global memory, so one teacher's
preferences never influence another's materials. Learning happens through in-context memory
(preferences injected into prompts), not by retraining any model.

Privacy safeguards (applied to every user, GDPR used as the baseline):
* free text is scrubbed of e-mail addresses, phone numbers and URLs before storage;
* the curator is instructed to keep only preferences about materials;
* teachers can view, edit, export and erase their memory, or switch it off.
"""
from __future__ import annotations

import re

from . import agents, llm, settings, store
from .schemas import Feedback, Preference

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d")
_URL = re.compile(r"https?://\S+")


def scrub(text: str) -> str:
    """Remove obvious direct identifiers from free text."""
    text = _EMAIL.sub("[email removed]", text or "")
    text = _URL.sub("[link removed]", text)
    return _PHONE.sub("[number removed]", text).strip()


def active(teacher_id: str) -> bool:
    return bool(settings.get().memory.get("enabled", True)) and store.memory_enabled(teacher_id)


def preferences_for(teacher_id: str, subject: str) -> list[Preference]:
    if not active(teacher_id):
        return []
    return store.get_preferences(teacher_id, store.subject_key(subject))


async def record_feedback(fb: Feedback) -> bool:
    """Store feedback and consolidate when enough has accumulated. Returns True if consolidated."""
    fb = fb.model_copy(update={
        "subject": store.subject_key(fb.subject),
        "improvement": scrub(fb.improvement),
        "comment": scrub(fb.comment),
    })
    store.add_feedback(fb)
    if not active(fb.teacher_id):
        return False
    pending = store.pending_feedback(fb.teacher_id, fb.subject)
    if len(pending) >= int(settings.get().memory.get("consolidate_every", 3)):
        await consolidate(fb.teacher_id, fb.subject)
        return True
    return False


async def consolidate(teacher_id: str, subject: str) -> list[Preference]:
    """Run the memory curator over pending feedback (also called when the system is idle)."""
    subject = store.subject_key(subject)
    pending = store.pending_feedback(teacher_id, subject)
    current = store.get_preferences(teacher_id, subject)
    if not pending:
        return current
    system, user, schema = agents.curator_messages(subject, current, pending)
    seed = llm.stage_seed(teacher_id, subject, "memory_curator", pending[-1]["id"])
    text, _ = await llm.chat(
        "memory_curator", system, user, seed=seed, json_schema=schema, mock_reply=agents.MOCK_CURATOR
    )
    try:
        items = llm.parse_json_lenient(text).get("preferences", [])
        prefs = [Preference(text=scrub(str(i["text"]))[:300], evidence=int(i.get("evidence", 1)))
                 for i in items if str(i.get("text", "")).strip()]
    except Exception:  # noqa: BLE001 - keep the previous memory if the curator output is unusable
        return current
    prefs = prefs[: int(settings.get().memory.get("max_preferences", 20))]
    store.replace_preferences(teacher_id, subject, prefs, reason="consolidated")
    store.mark_consolidated([p["id"] for p in pending])
    return prefs


def edit(teacher_id: str, subject: str, texts: list[str]) -> list[Preference]:
    """Teacher-side rectification: replace the memory with the edited list."""
    subject = store.subject_key(subject)
    old = {p.text: p.evidence for p in store.get_preferences(teacher_id, subject)}
    prefs = [Preference(text=scrub(t)[:300], evidence=old.get(t, 1)) for t in texts if t.strip()]
    store.replace_preferences(teacher_id, subject, prefs, reason="edited")
    return prefs


def forget(teacher_id: str, subject: str) -> None:
    subject = store.subject_key(subject)
    store.replace_preferences(teacher_id, subject, [], reason="erased")


async def consolidate_idle() -> int:
    """Consolidate every scope with pending feedback. Called while the system is idle."""
    scopes = store.pending_scopes()
    for teacher_id, subject in scopes:
        await consolidate(teacher_id, subject)
    return len(scopes)
