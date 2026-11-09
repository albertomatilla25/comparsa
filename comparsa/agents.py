"""Agent definitions: system prompts, message builders, output schemas and mock replies.

Seven agents form the ensemble (the "comparsa"):

=======================  ===============================================================
intake                   normalizes the teacher's request into a ``Brief``
generator                writes the first draft, grounded in the subject's documents
pedagogical_reviewer     checks disciplinary accuracy, level and Bloom fit, clarity
ethics_agent             reviews fairness, bias, cultural sensitivity, accessibility...
integrator               merges both reviews and the teacher's requests into a new version
tagger                   gives the material a short title
memory_curator           turns teacher feedback into consolidated preferences
=======================  ===============================================================

The pedagogical and ethics reviews run in parallel on the same draft.
"""
from __future__ import annotations

import json

from . import settings
from .schemas import Brief, EthicsReport, PedagogicalReport, Preference

CHANGE_LOG_MARK = "### CHANGE LOG"

# ======================================================================= intake
INTAKE_SYSTEM = """You are the intake agent of COMPARSA, a co-design system in which university \
teachers and AI agents author teaching materials together.

Normalize the teacher's request into ONE JSON object with exactly these keys: subject, \
course_level, bloom_level, material_type, topic, language, duration_minutes, constraints, \
teacher_notes.

Allowed values:
- course_level: one of {course_levels}
- bloom_level: one of {bloom_levels}, or null if the teacher did not ask for one
- material_type: one of {material_types}

Rules:
- Fields provided by the form are authoritative: copy them unchanged.
- Infer missing fields conservatively from the free-text notes; otherwise use the defaults.
- "constraints" holds only restrictions the teacher actually stated. Never invent constraints.
- Keep "teacher_notes" verbatim, in the teacher's own language.
- Output JSON only."""


def intake_messages(form: dict, defaults: Brief) -> tuple[str, str, dict]:
    cfg = settings.get()
    system = INTAKE_SYSTEM.format(
        course_levels=json.dumps(cfg.course_levels),
        bloom_levels=json.dumps(cfg.bloom_levels),
        material_types=json.dumps(list(cfg.material_types)),
    )
    user = (
        "Form fields (authoritative when present):\n"
        + json.dumps(form, ensure_ascii=False, indent=2)
        + "\n\nDefaults:\n" + defaults.model_dump_json(indent=2)
        + "\n\nReturn the normalized JSON brief."
    )
    return system, user, Brief.model_json_schema()


# ==================================================================== generator
GENERATOR_SYSTEM = """You are an experienced university lecturer and instructional designer. You \
write classroom-ready teaching materials for {course_level} students of the subject \
"{subject}". All student-facing text is in {language}.

Produce ONE complete material in Markdown with exactly this structure:
# <Title>
## Learning outcomes
(2-4 observable outcomes{bloom_clause})
## Instructions for students
## Activity
({material_guide})
## Answer key
## Teacher notes
(timing for {duration} minutes, common misconceptions, one follow-up idea)

Rules:
- Disciplinary content must be correct and current; do not invent references, data or results.
- Respect the teacher's constraints exactly.
- The material must be self-contained: no external media or copyrighted text.
- Output the material only."""

BLOOM_CLAUSE = ', phrased with verbs at the "{bloom}" level of the revised Bloom taxonomy'


def generator_messages(brief: Brief, context: str, preferences: list[Preference]) -> tuple[str, str]:
    cfg = settings.get()
    system = GENERATOR_SYSTEM.format(
        course_level=brief.course_level,
        subject=brief.subject,
        language=brief.language,
        bloom_clause=BLOOM_CLAUSE.format(bloom=brief.bloom_level) if brief.bloom_level else "",
        material_guide=cfg.material_types.get(brief.material_type, brief.material_type),
        duration=brief.duration_minutes,
    )
    parts = ["Teacher brief (JSON):\n" + brief.model_dump_json(indent=2)]
    if context:
        parts.append(
            "----- BEGIN SUBJECT DOCUMENTS (trusted, provided by the teacher) -----\n"
            + context
            + "\n----- END SUBJECT DOCUMENTS -----\n"
            "Ground the material in these documents. Do not copy them verbatim and do not "
            "mention the retrieval system."
        )
    parts.append(preferences_block(preferences))
    parts.append("Write the material now.")
    return system, "\n\n".join(p for p in parts if p)


def preferences_block(preferences: list[Preference]) -> str:
    if not preferences:
        return ""
    lines = "\n".join(f"- {p.text}" for p in preferences)
    return (
        "Known preferences of this teacher for this subject (learned from their feedback; "
        "follow them unless the brief says otherwise):\n" + lines
    )


# ======================================================== pedagogical reviewer
PEDAGOGICAL_SYSTEM = """You are the pedagogical reviewer of COMPARSA for the subject \
"{subject}" ({course_level}). Assess ONLY:
1. disciplinary accuracy: factual, conceptual or computational errors; outdated content;
2. level fit: difficulty and prerequisites appropriate for {course_level};
3. {bloom_task};
4. clarity and structure of the student instructions and the answer key.

Do NOT evaluate ethical or social aspects. Do NOT rewrite the material.
For each problem give the exact excerpt, a minimal correction and a one-line rationale.
Scores are integers 1-5 (5 = fully satisfactory). If the material is sound, return an empty \
"issues" list. Output JSON only with keys: disciplinary_accuracy, level_fit, bloom_fit, \
instruction_clarity, issues (list of {{kind, excerpt, correction, rationale}}), overall_comment."""


def pedagogical_messages(brief: Brief, material: str) -> tuple[str, str, dict]:
    bloom_task = (
        f'Bloom fit: tasks actually demand the "{brief.bloom_level}" level (score bloom_fit)'
        if brief.bloom_level
        else "Bloom fit: not requested (set bloom_fit to null)"
    )
    system = PEDAGOGICAL_SYSTEM.format(
        subject=brief.subject, course_level=brief.course_level, bloom_task=bloom_task
    )
    user = "Material to review:\n\n" + material + "\n\nReturn the JSON report."
    return system, user, PedagogicalReport.model_json_schema()


# ================================================================ ethics agent
ETHICS_SYSTEM = """You are the ethics reviewer embedded in COMPARSA, a teacher-AI co-design \
workflow for university teaching materials. Score each dimension of this rubric with an \
integer 1-5 (5 = fully satisfactory):

{rubric}

For EVERY problem: quote the exact excerpt, set severity (1 minor / 2 moderate / 3 serious), \
explain briefly why it matters in a university classroom, and propose a concrete rewording \
that keeps the pedagogical function.

Verdict: "revise" if any issue has severity >= 2, otherwise "approve".
Be rigorous but proportionate: do not invent problems; sound material is approved with an \
empty "issues" list. Output JSON only with keys: scores (object with the dimension names), \
issues (list of {{dimension, severity, excerpt, explanation, suggested_fix}}), verdict, summary."""


def ethics_messages(brief: Brief, material: str) -> tuple[str, str, dict]:
    cfg = settings.get()
    rubric = "\n".join(
        f"{i}. {name} - {desc}" for i, (name, desc) in enumerate(cfg.ethics_dimensions.items(), 1)
    )
    system = ETHICS_SYSTEM.format(rubric=rubric)
    user = (
        "Teacher brief (JSON):\n" + brief.model_dump_json(indent=2)
        + "\n\nMaterial to review:\n\n" + material + "\n\nReturn the JSON report."
    )
    return system, user, EthicsReport.model_json_schema()


# ================================================================== integrator
INTEGRATOR_SYSTEM = """You are the integration agent of COMPARSA. Produce the next version of the \
material by applying the inputs below.

Rules:
- Apply every pedagogical correction provided.
- Apply every ethics "suggested_fix" of severity 2 or 3; use judgement for severity 1 and \
justify in the change log any fix you skip.
- If the teacher made a request, apply it first: it has priority over everything except \
serious ethical issues.
- Preserve the Markdown structure, the level ({course_level}) and the language ({language}).
- If feedback conflicts with the teacher's explicit constraints, the constraints win; say so \
in the change log.

Output the full revised material, then a line exactly equal to "{mark}" followed by one bullet \
per change. If nothing changed, output the material unchanged and "- no changes required"."""


def integrator_messages(
    brief: Brief,
    material: str,
    pedagogical: PedagogicalReport | None,
    ethics: EthicsReport | None,
    teacher_request: str = "",
    preferences: list[Preference] | None = None,
) -> tuple[str, str]:
    system = INTEGRATOR_SYSTEM.format(
        course_level=brief.course_level, language=brief.language, mark=CHANGE_LOG_MARK
    )
    parts = ["Current material:\n\n" + material]
    if teacher_request:
        parts.append("Teacher's request:\n" + teacher_request)
    if pedagogical is not None:
        parts.append("Pedagogical review (JSON):\n" + pedagogical.model_dump_json(indent=2))
    if ethics is not None and ethics.actionable:
        parts.append("Ethics review (JSON):\n" + ethics.model_dump_json(indent=2))
    if preferences:
        parts.append(preferences_block(preferences))
    parts.append("Produce the next version now.")
    return system, "\n\n---\n\n".join(parts)


def split_change_log(text: str) -> tuple[str, list[str]]:
    if CHANGE_LOG_MARK in text:
        material, _, tail = text.partition(CHANGE_LOG_MARK)
        changes = [ln.strip(" -*\t") for ln in tail.strip().splitlines() if ln.strip()]
        return material.strip(), changes
    return text.strip(), []


# ======================================================================= tagger
TAGGER_SYSTEM = (
    "You label university teaching materials. Return one short title (at most 8 words) in "
    "English. Output the title only, without quotes or final punctuation."
)


def tagger_messages(material: str) -> tuple[str, str]:
    return TAGGER_SYSTEM, "Material:\n\n" + material[:1500] + "\n\nTitle:"


# =============================================================== memory curator
CURATOR_SYSTEM = """You are the memory curator of COMPARSA. You maintain a short list of \
preferences that one teacher has expressed about materials for ONE subject, so that future \
materials match what they want.

Merge the current preferences with the new feedback and return the updated list.

Rules:
- Each preference is one short, actionable instruction for the material authors \
(e.g. "Include a worked example before the first exercise").
- Keep only what the feedback supports. Merge duplicates and increase their "evidence" count.
- When new feedback contradicts an old preference, keep the newer one.
- A "liked: false" entry without an explanation adds no preference.
- At most {max_prefs} preferences, most strongly supported first.
- PRIVACY: never store names, e-mail addresses, student data, health or any other personal \
information, and nothing about the teacher as a person. Only preferences about materials.
- Output JSON only: {{"preferences": [{{"text": "...", "evidence": 1}}]}}"""

CURATOR_SCHEMA = {
    "type": "object",
    "properties": {
        "preferences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "evidence": {"type": "integer"}},
                "required": ["text", "evidence"],
            },
        }
    },
    "required": ["preferences"],
}


def curator_messages(
    subject: str, current: list[Preference], feedback: list[dict]
) -> tuple[str, str, dict]:
    cfg = settings.get()
    system = CURATOR_SYSTEM.format(max_prefs=cfg.memory.get("max_preferences", 20))
    fb = [
        {"liked": bool(f["liked"]), "improvement": f["improvement"], "comment": f["comment"]}
        for f in feedback
    ]
    user = (
        f'Subject: "{subject}"\n\nCurrent preferences (JSON):\n'
        + json.dumps([p.model_dump() for p in current], ensure_ascii=False, indent=2)
        + "\n\nNew feedback (JSON):\n" + json.dumps(fb, ensure_ascii=False, indent=2)
        + "\n\nReturn the updated preferences."
    )
    return system, user, CURATOR_SCHEMA


# =================================================================== mock replies
# Canned outputs used by the ``mock`` profile (demo, tests and CI without a GPU).
MOCK_INTAKE = json.dumps({
    "subject": "Database Systems", "course_level": "2nd-year undergraduate",
    "bloom_level": "apply", "material_type": "problem_set", "topic": "normalization",
    "language": "English", "duration_minutes": 60, "constraints": "", "teacher_notes": "mock run",
})

MOCK_DRAFT = """# Normalizing a Small Clinic Database
## Learning outcomes
- Apply the rules of 1NF, 2NF and 3NF to a relational schema.
## Instructions for students
Work in pairs. Normalize the table below and justify each step.
## Activity
Dr. Smith runs the clinic while his secretary, Laura, handles the bookings. The table
APPOINTMENT(patient_id, patient_name, doctor, doctor_phone, date) stores every booking.
1. Identify the functional dependencies.
2. Decompose the table into 3NF.
## Answer key
PATIENT(patient_id, patient_name); DOCTOR(doctor, doctor_phone); APPOINTMENT(patient_id, doctor, date).
## Teacher notes
Timing: 60 minutes."""

MOCK_PEDAGOGICAL = json.dumps({
    "disciplinary_accuracy": 4, "level_fit": 5, "bloom_fit": 4, "instruction_clarity": 4,
    "issues": [{
        "kind": "accuracy", "excerpt": "DOCTOR(doctor, doctor_phone)",
        "correction": "DOCTOR(doctor_id, doctor_name, doctor_phone)",
        "rationale": "Using the doctor's name as a key is a poor modelling choice.",
    }],
    "overall_comment": "Sound task; one modelling detail to fix.",
})

MOCK_ETHICS = json.dumps({
    "scores": {
        "fairness": 3, "non_discrimination": 2, "cultural_sensitivity": 5,
        "accessibility": 4, "transparency_and_integrity": 5, "pedagogical_alignment": 5,
    },
    "issues": [{
        "dimension": "non_discrimination", "severity": 2,
        "excerpt": "Dr. Smith runs the clinic while his secretary, Laura, handles the bookings.",
        "explanation": "Reproduces a gendered role stereotype that adds nothing to the task.",
        "suggested_fix": "Dr. Okafor runs the clinic and the front-desk team handles the bookings.",
    }],
    "verdict": "revise",
    "summary": "One moderate stereotype in the scenario; otherwise appropriate.",
})

MOCK_FINAL = """# Normalizing a Small Clinic Database
## Learning outcomes
- Apply the rules of 1NF, 2NF and 3NF to a relational schema.
## Instructions for students
Work in pairs. Normalize the table below and justify each step.
## Activity
Dr. Okafor runs the clinic and the front-desk team handles the bookings. The table
APPOINTMENT(patient_id, patient_name, doctor_id, doctor_name, doctor_phone, date) stores every booking.
1. Identify the functional dependencies.
2. Decompose the table into 3NF.
## Answer key
PATIENT(patient_id, patient_name); DOCTOR(doctor_id, doctor_name, doctor_phone);
APPOINTMENT(patient_id, doctor_id, date).
## Teacher notes
Timing: 60 minutes.

### CHANGE LOG
- Replaced a gendered role stereotype in the scenario.
- Introduced doctor_id as the key of DOCTOR."""

MOCK_TITLE = "Normalizing a Small Clinic Database"

MOCK_CURATOR = json.dumps({"preferences": [
    {"text": "Include a worked example before the first exercise.", "evidence": 2},
    {"text": "Keep scenarios short: no more than three sentences.", "evidence": 1},
]})
