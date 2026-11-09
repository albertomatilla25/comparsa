"""Data models shared by agents, pipeline, storage and UI."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class Brief(BaseModel):
    """What the teacher asks for. Validated against the lists in the configuration."""

    subject: str = "general"                 # subject (course) id; selects the RAG collection
    course_level: str = "2nd-year undergraduate"
    bloom_level: Optional[str] = None        # optional target cognitive level
    material_type: str = "problem_set"
    topic: str = ""
    language: str = "English"                # language of the student-facing material
    duration_minutes: int = Field(default=60, ge=5, le=600)
    constraints: str = ""                    # explicit restrictions stated by the teacher
    teacher_notes: str = ""                  # free-text request, verbatim


class PedagogicalIssue(BaseModel):
    kind: str = "other"   # accuracy | level_fit | bloom_fit | clarity | structure | other
    excerpt: str = ""
    correction: str = ""
    rationale: str = ""


class PedagogicalReport(BaseModel):
    disciplinary_accuracy: int = Field(default=3, ge=1, le=5)
    level_fit: int = Field(default=3, ge=1, le=5)
    bloom_fit: Optional[int] = Field(default=None, ge=1, le=5)
    instruction_clarity: int = Field(default=3, ge=1, le=5)
    issues: list[PedagogicalIssue] = []
    overall_comment: str = ""


class EthicsIssue(BaseModel):
    dimension: str = "fairness"
    severity: int = Field(default=1, ge=1, le=3)  # 1 minor / 2 moderate / 3 serious
    excerpt: str = ""
    explanation: str = ""
    suggested_fix: str = ""


class EthicsReport(BaseModel):
    scores: dict[str, int] = {}
    issues: list[EthicsIssue] = []
    verdict: Literal["approve", "revise"] = "approve"
    summary: str = ""

    @property
    def actionable(self) -> bool:
        return self.verdict == "revise" or bool(self.issues)


class StageRecord(BaseModel):
    stage: str
    model: str
    seed: int
    temperature: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    ttft_s: Optional[float] = None
    ok: bool = True
    error: str = ""


class Material(BaseModel):
    """One co-created material and the trace of how it was produced."""

    material_id: str
    teacher_id: str
    brief: Brief
    title: str = ""
    draft: str = ""
    pedagogical_report: Optional[PedagogicalReport] = None
    ethics_report: Optional[EthicsReport] = None
    final: str = ""
    change_log: list[str] = []
    rag_trace: dict[str, Any] = Field(default_factory=dict)
    memory_used: list[str] = []
    stages: list[StageRecord] = []
    version: int = 1
    wall_s: float = 0.0


class Feedback(BaseModel):
    """End-of-material rating collected from the teacher."""

    material_id: str
    teacher_id: str
    subject: str
    liked: bool
    improvement: str = ""     # "What would you improve?"
    comment: str = ""         # free text


class Preference(BaseModel):
    """A consolidated, reusable preference for one teacher in one subject."""

    text: str
    evidence: int = 1         # how many feedback entries support it
