"""Command-line entry point.

    python -m comparsa ui [--host 0.0.0.0 --port 7860]   # web interface
    python -m comparsa demo                     # one full co-design cycle (mock profile)
    python -m comparsa ingest TEACHER SUBJECT FILE...
    python -m comparsa consolidate TEACHER SUBJECT
    python -m comparsa export TEACHER > data.json
    python -m comparsa erase TEACHER
    python -m comparsa download [--profile lite|full] [--check]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from . import memory, pipeline, rag, settings, store


async def _demo() -> None:
    form = {"subject": "Database Systems", "course_level": "2nd-year undergraduate",
            "bloom_level": "apply", "material_type": "problem_set", "topic": "normalization"}
    m = await pipeline.create(form, "demo-teacher",
                              on_event=lambda k, p: print(f"· {p}") if k == "stage" else None)
    print(f"\n{m.final}\n\nChanges: {m.change_log}\nEthics: {m.ethics_report.summary}")
    await pipeline.feedback(m, liked=True, improvement="Add a worked example first")
    print(f"Profile: {settings.get().profile} · wall time {m.wall_s:.2f}s")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="comparsa")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo")
    ui = sub.add_parser("ui"); ui.add_argument("--host", default="127.0.0.1"); ui.add_argument("--port", type=int, default=7860)
    ing = sub.add_parser("ingest"); ing.add_argument("teacher"); ing.add_argument("subject"); ing.add_argument("files", nargs="+")
    con = sub.add_parser("consolidate"); con.add_argument("teacher"); con.add_argument("subject")
    exp = sub.add_parser("export"); exp.add_argument("teacher")
    era = sub.add_parser("erase"); era.add_argument("teacher")
    dl = sub.add_parser("download"); dl.add_argument("--profile"); dl.add_argument("--check", action="store_true")
    a = p.parse_args(argv)

    if a.cmd == "download":
        from . import models
        try:
            missing = models.download(a.profile, check_only=a.check)
        except (models.DownloadError, ValueError) as err:
            print(err, file=sys.stderr)
            return 1
        return 1 if missing else 0
    if a.cmd == "ui":
        from . import ui as web
        web.launch(a.host, a.port)
    elif a.cmd == "demo":
        asyncio.run(_demo())
    elif a.cmd == "ingest":
        store.ensure_teacher(a.teacher)
        for f in a.files:
            print(f"{f}: {asyncio.run(rag.ingest(a.teacher, a.subject, f))} chunks")
    elif a.cmd == "consolidate":
        for pref in asyncio.run(memory.consolidate(a.teacher, a.subject)):
            print(f"- {pref.text} ({pref.evidence})")
    elif a.cmd == "export":
        json.dump(store.export_teacher(a.teacher), sys.stdout, ensure_ascii=False, indent=2, default=str)
    elif a.cmd == "erase":
        store.erase_teacher(a.teacher)
        rag.erase_teacher(a.teacher)
        print(f"All data of '{a.teacher}' erased.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
