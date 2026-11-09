"""Export a material to Markdown or Word (.docx)."""
from __future__ import annotations

import re
from pathlib import Path

from .schemas import Material


def to_markdown(m: Material, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(m.final + "\n", encoding="utf-8")
    return path


def _add_runs(paragraph, text: str) -> None:
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part:
            paragraph.add_run(part)


def to_docx(m: Material, path: str | Path) -> Path:
    import docx

    path = Path(path)
    doc = docx.Document()
    for line in m.final.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)", stripped)
        if heading:
            doc.add_heading(heading.group(2), level=len(heading.group(1)))
        elif re.match(r"^[-*]\s+", stripped):
            _add_runs(doc.add_paragraph(style="List Bullet"), stripped[2:].strip())
        elif re.match(r"^\d+[.)]\s+", stripped):
            _add_runs(doc.add_paragraph(style="List Number"), re.sub(r"^\d+[.)]\s+", "", stripped))
        else:
            _add_runs(doc.add_paragraph(), stripped)
    doc.save(str(path))
    return path
