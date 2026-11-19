"""Web interface (Gradio) with a custom, minimal theme.

Screens: Create · Library · Memory · Settings. Run with ``python -m comparsa ui``.
No external fonts or scripts are loaded, so no request leaves the server when the app opens.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import html
import time
from pathlib import Path

import gradio as gr

from . import __version__, export, memory, pipeline, rag, settings, store
from .schemas import Material

# ------------------------------------------------------------------ look and feel
FONT_STACK = ["-apple-system", "BlinkMacSystemFont", "SF Pro Text", "Segoe UI",
              "Helvetica Neue", "Arial", "sans-serif"]
MONO_STACK = ["SF Mono", "Menlo", "Consolas", "monospace"]

INK, MUTED, LINE, PAPER, CANVAS, ACCENT = "#1d1d1f", "#6e6e73", "#e3e3e8", "#ffffff", "#f5f5f7", "#1f5fbf"

THEME = gr.themes.Base(
    primary_hue="blue", neutral_hue="gray", radius_size="md", font=FONT_STACK, font_mono=MONO_STACK,
).set(
    body_background_fill=CANVAS, body_text_color=INK, body_text_color_subdued=MUTED,
    background_fill_primary=PAPER, background_fill_secondary=CANVAS,
    block_background_fill=PAPER, block_border_color=LINE, block_border_width="1px",
    block_radius="14px", block_shadow="none", block_label_text_color=MUTED,
    block_title_text_color=INK, block_label_background_fill=PAPER,
    panel_background_fill=PAPER, panel_border_color=LINE, border_color_primary=LINE,
    input_background_fill=CANVAS, input_border_color="transparent", input_border_color_focus=ACCENT,
    input_radius="10px", input_shadow="none", input_shadow_focus="0 0 0 3px rgba(31,95,191,.15)",
    button_primary_background_fill=INK, button_primary_background_fill_hover="#000000",
    button_primary_text_color="#ffffff", button_primary_border_color=INK,
    button_secondary_background_fill=PAPER, button_secondary_background_fill_hover=CANVAS,
    button_secondary_text_color=INK, button_secondary_border_color=LINE,
    button_cancel_background_fill=PAPER, button_cancel_text_color="#b3261e", button_cancel_border_color="#f0c9c6",
    button_cancel_background_fill_hover="#fdf1f0",
    button_large_radius="999px", button_medium_radius="999px", button_small_radius="999px",
    color_accent=ACCENT, color_accent_soft="#eaf1fb", link_text_color=ACCENT,
    checkbox_label_background_fill=PAPER, shadow_drop="none", shadow_drop_lg="none", layout_gap="14px",
)

CSS = f"""
footer, .built-with, .show-api {{ display: none !important; }}
.gradio-container {{ max-width: 1180px !important; width: 100% !important; margin: 0 auto !important; padding: 40px 28px 64px !important; }}
.masthead {{ display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 28px; }}
.masthead .word {{ font-size: 22px; font-weight: 600; letter-spacing: -0.02em; color: {INK}; }}
.masthead .tag {{ font-size: 14px; color: {MUTED}; }}
.signin {{ max-width: 460px; margin: 8vh auto 0 !important; }}
.signin h1 {{ font-size: 34px; font-weight: 600; letter-spacing: -0.03em; margin: 0 0 6px; }}
.signin p, .notice p {{ color: {MUTED}; line-height: 1.55; }}
.notice {{ font-size: 13px; }}
.status {{ font-size: 13px; color: {MUTED}; min-height: 20px; }}
.status strong {{ color: {INK}; font-weight: 500; }}
.sheet {{ padding: 20px 28px !important; min-height: 460px; max-height: 72vh;
          overflow-y: auto !important; scroll-behavior: auto; }}
.sheet .prose, .sheet > div {{ border: none !important; background: transparent !important; }}
.placeholder {{ color: {MUTED}; padding-top: 180px; text-align: center; font-size: 14px; }}
.sheet h1 {{ font-size: 24px; letter-spacing: -0.02em; }}
.sheet h2 {{ font-size: 16px; margin-top: 22px; }}
.notes {{ font-size: 13px; color: {MUTED}; }}
.notes h4 {{ color: {INK}; font-size: 13px; font-weight: 600; margin: 14px 0 4px; }}
.tabs > .tab-nav, [role="tablist"] {{ border-bottom: 1px solid {LINE} !important; }}
[role="tab"] {{ font-size: 14px !important; color: {MUTED} !important; }}
[role="tab"][aria-selected="true"] {{ color: {INK} !important; }}
.quiet {{ color: {MUTED}; font-size: 13px; }}
.req [data-testid="block-info"]::after {{ content: " *"; color: #c62828; font-weight: 700; }}
.need {{ color: #c62828; font-size: 14px; font-weight: 600; }}
.need:empty {{ display: none; }}
.doclist, .doclist * {{ font-family: inherit !important; font-size: 13px !important; }}
.doclist th, .doclist th * {{ color: {MUTED} !important; font-weight: 500 !important; }}
table.doclist {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 12px; overflow: hidden; }}
table.doclist, table.doclist tr, table.doclist th, table.doclist td {{ border: none !important; }}
table.doclist th, table.doclist td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #eee !important; }}
table.doclist tr:last-child td {{ border-bottom: none !important; }}
.actions {{ align-items: flex-end !important; }}
.actions > button, .actions > .upload-button, .actions button {{ flex-grow: 0 !important; height: 44px !important; min-width: 180px !important; white-space: nowrap !important; align-self: flex-end !important; margin-bottom: 1px; }}
.signout {{ max-width: 140px; }}
h4 {{ font-size: 13px !important; font-weight: 600 !important; margin: 18px 0 2px !important; }}
"""

STAGES = {
    "intake": "Reading your brief",
    "context": "Gathering your documents and preferences",
    "generator": "Writing a first draft",
    "reviews": "Reviewing pedagogy and ethics in parallel",
    "integrator": "Applying the reviews",
}

NOTICE = """**Before you start.** COMPARSA stores the materials you create, the documents you add \
and the short ratings you give, linked only to the identifier you choose here. Use a pseudonym, \
not your name. Your ratings become preferences used only for your own materials in the same \
subject. Models run on this server unless the administrator connects an external service. You \
can view, export or erase everything, and switch memory off, at any time in Settings."""

PLACEHOLDER = '<div class="placeholder">Your material will appear here.</div>'
MATERIAL_TYPES = [(k.replace("_", " ").capitalize(), k) for k in settings.get().material_types]
BLOOM = [("Not specified", "")] + [(b.capitalize(), b) for b in settings.get().bloom_levels]
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
_BUSY = {"n": 0}


# ------------------------------------------------------------------ helpers
def _subjects(teacher: str) -> list[str]:
    return [s["display_name"] for s in store.list_subjects(teacher)] if teacher else []


def _masthead(teacher: str) -> str:
    who = f'<span class="tag">Signed in as <b>{teacher}</b></span>' if teacher else ""
    return f'<div class="masthead"><span class="word">comparsa</span>{who}</div>'


def _status(text: str, done: bool = False) -> str:
    return f"<strong>{text}</strong>" if done else f"{text}…"


def _review_notes(m: Material) -> str:
    out: list[str] = []
    p = m.pedagogical_report
    if p:
        scores = f"accuracy {p.disciplinary_accuracy}/5 · level {p.level_fit}/5 · clarity {p.instruction_clarity}/5"
        if p.bloom_fit:
            scores += f" · Bloom {p.bloom_fit}/5"
        out.append(f"#### Pedagogical review\n{scores}")
        out += [f"- {i.excerpt[:90]} → {i.correction[:90]}" for i in p.issues]
    e = m.ethics_report
    if e:
        out.append(f"#### Ethics review\n{'Changes suggested' if e.actionable else 'No concerns'}. {e.summary}")
        out += [f"- {i.dimension.replace('_', ' ')}: {i.explanation}" for i in e.issues]
    if m.change_log:
        out.append("#### What changed\n" + "\n".join(f"- {c}" for c in m.change_log))
    if m.rag_trace.get("hits"):
        out.append("#### Grounded in\n" + "\n".join(
            f"- {h['filename']}, part {h['position'] + 1}" for h in m.rag_trace["hits"]))
    if m.memory_used:
        out.append("#### Your preferences applied\n" + "\n".join(f"- {t}" for t in m.memory_used))
    return "\n".join(out)


async def _stream(run, on_done_status: str):
    """Run a pipeline coroutine factory and yield (status, sheet, notes, material) as it progresses."""
    queue: asyncio.Queue = asyncio.Queue()
    buffer = {"text": ""}

    def on_event(kind, payload):
        queue.put_nowait((kind, payload))

    _BUSY["n"] += 1
    task = asyncio.create_task(run(on_event))
    status, sheet = "Starting…", ""
    try:
        while True:
            if queue.empty() and task.done():
                task.result()  # re-raises the pipeline error, if any
                raise RuntimeError("the pipeline stopped without a result")
            getter = asyncio.ensure_future(queue.get())
            await asyncio.wait({getter, task}, return_when=asyncio.FIRST_COMPLETED)
            if not getter.done():
                getter.cancel()
                continue  # the task finished: drain the queue or surface its error
            kind, payload = getter.result()
            if kind == "stage":
                status = _status(STAGES.get(payload, payload))
                if payload == "integrator":
                    buffer["text"] = ""
            elif kind in ("draft_token", "final_token"):
                buffer["text"] += payload
                sheet = buffer["text"].split("### CHANGE LOG")[0]
            elif kind == "done":
                m: Material = payload
                yield _status(on_done_status, done=True), m.final, _review_notes(m), m
                break
            yield status, sheet, gr.update(), gr.update()
        await task
    except Exception as err:  # noqa: BLE001 - surface the error to the teacher
        task.cancel()
        raise gr.Error(f"Something went wrong: {err}") from err
    finally:
        _BUSY["n"] -= 1


# ------------------------------------------------------------------ handlers: session
def sign_in(teacher: str, accepted: bool):
    teacher = (teacher or "").strip()
    if not ID_RE.match(teacher):
        raise gr.Error("Use 3–32 letters, numbers, dots, dashes or underscores.")
    row = store.ensure_teacher(teacher)
    if not row.get("notice_accepted_at"):
        if not accepted:
            raise gr.Error("Please read and accept the notice to continue.")
        store.accept_notice(teacher)
    subjects = _subjects(teacher)
    pick = gr.update(choices=subjects, value=subjects[0] if subjects else None)
    return (teacher, gr.update(visible=False), gr.update(visible=True),
            _masthead(teacher), pick, pick, pick, store.memory_enabled(teacher))


def sign_out():
    return "", gr.update(visible=True), gr.update(visible=False), ""


# ------------------------------------------------------------------ handlers: create
def check_form(teacher, subject, new_subject, topic):
    """Red hint under the Create button listing what is still missing (empty when complete)."""
    if not teacher:
        return "Sign in first."
    missing = []
    if not ((new_subject or "").strip() or (subject or "").strip()):
        missing.append("<b>Subject</b> (pick one, or type a new one in <b>New subject</b>)")
    if not (topic or "").strip():
        missing.append("<b>Topic</b>")
    return ("&#9888; Before creating, fill in: " + " &middot; ".join(missing) + ".") if missing else ""


async def create(teacher, subject, course, mtype, bloom, topic, language, duration, constraints, notes,
                 new_subject=""):
    subject = (new_subject or "").strip() or (subject or "").strip()
    missing = ("Sign in first." if not teacher else
               "Choose a subject, or type a new one in 'New subject'." if not subject else
               "Write the topic of the material." if not (topic or "").strip() else "")
    if missing:
        yield (_status(missing, done=True),) + (gr.update(),) * 6
        return
    form = {"subject": subject, "course_level": course, "material_type": mtype,
            "bloom_level": bloom or None, "topic": topic, "language": language or "English",
            "duration_minutes": int(duration or 60), "constraints": constraints, "teacher_notes": notes}
    async for status, sheet, notes_md, m in _stream(
            lambda cb: pipeline.create(form, teacher, on_event=cb), "Ready for your review"):
        done = isinstance(m, Material)
        yield (status, sheet, notes_md, m if done else gr.update(),
               gr.update(value=m.final) if done else gr.update(),
               gr.update(visible=done) if done else gr.update(),
               gr.update(visible=False))


async def revise(m: Material, edited: str, request: str):
    if not isinstance(m, Material):
        raise gr.Error("Create a material first.")
    if not (request or "").strip():
        raise gr.Error("Describe the change you would like.")
    if edited and edited.strip() != m.final.strip():
        m = m.model_copy(update={"final": edited})
        store.save_teacher_edit(m.material_id, m.version, edited)
    async for status, sheet, notes_md, new in _stream(
            lambda cb: pipeline.revise(m, request, on_event=cb), "Updated"):
        done = isinstance(new, Material)
        yield (status, sheet, notes_md, new if done else gr.update(),
               gr.update(value=new.final) if done else gr.update(), "" if done else gr.update())


def accept(m: Material, edited: str):
    if not isinstance(m, Material):
        raise gr.Error("Create a material first.")
    if edited and edited.strip() != m.final.strip():
        m = m.model_copy(update={"final": edited})
        store.save_teacher_edit(m.material_id, m.version, edited)
    out = Path(tempfile.mkdtemp(prefix="comparsa-"))
    stem = re.sub(r"[^A-Za-z0-9]+", "-", m.title or "material").strip("-")[:60] or "material"
    files = [str(export.to_docx(m, out / f"{stem}.docx")), str(export.to_markdown(m, out / f"{stem}.md"))]
    return m, m.final, files, gr.update(visible=True), _status("Saved", done=True)


async def send_feedback(m: Material, liked: str, improvement: str, comment: str):
    if not isinstance(m, Material):
        raise gr.Error("Create a material first.")
    if liked not in ("Yes", "No"):
        raise gr.Error("Tell us whether you liked it.")
    consolidated = await pipeline.feedback(m, liked == "Yes", improvement or "", comment or "")
    note = " Your preferences for this subject have been updated." if consolidated else ""
    return gr.update(visible=False), _status("Thank you. This will shape your next materials in "
                                             f"{m.brief.subject}.{note}", done=True), None, "", ""


# ------------------------------------------------------------------ handlers: library
def _docs_rows(teacher: str, subject: str) -> list[list]:
    rows = store.list_documents(teacher, store.subject_key(subject or "")) if teacher and subject else []
    return [[r["filename"], r["chunks"], time.strftime("%d %b %Y", time.localtime(r["added_at"])), r["doc_id"]]
            for r in rows]


def _docs_html(rows: list[list]) -> str:
    # a plain HTML table: always shows every row (the Dataframe component measured its height
    # wrongly when drawn in a hidden tab and showed only the first rows)
    if not rows:
        return '<p class="quiet">No documents in this subject yet.</p>'
    body = "".join(f"<tr><td>{html.escape(str(f))}</td><td>{n}</td><td>{d}</td></tr>" for f, n, d, _ in rows)
    return ('<table class="doclist"><thead><tr><th>File</th><th>Parts</th><th>Added</th></tr></thead>'
            f"<tbody>{body}</tbody></table>")


def _docs_table(teacher: str, subject: str):
    rows = _docs_rows(teacher, subject)
    return _docs_html(rows), gr.update(choices=[(r[0], r[3]) for r in rows], value=None)


async def add_documents(teacher, subject, files, new_subject=""):
    keep = (gr.update(),) * 6
    if not teacher:
        return ("Sign in first.",) + keep
    subject = (new_subject or "").strip() or (subject or "").strip()
    if not subject:
        return ("Choose a subject, or type a new one in 'New subject', then add the documents.",) + keep
    if not files:
        return ("Add at least one file.",) + keep
    added, failed, skipped = [], [], []
    for f in files:
        path = Path(f if isinstance(f, str) else f.name)
        try:
            n = await rag.ingest(teacher, subject, path, filename=path.name)
            added.append(f"{path.name} ({n} parts)")
        except rag.DuplicateDocument as dup:
            skipped.append(f"{path.name} (same text as {dup.existing})")
        except ValueError as err:  # unsupported type or no extractable text
            hint = " If it is a scanned PDF, export it with a text layer (OCR)." if "No extractable" in str(err) else ""
            failed.append(f"{path.name}: {err}{hint}")
        except Exception as err:  # noqa: BLE001 - e.g. embeddings server unreachable
            failed.append(f"{path.name}: {type(err).__name__}: {err}")
    msg = (f"Added {', '.join(added)}." if added else "") + (
        (" Already in this subject, not added again: " + "; ".join(skipped) + ".") if skipped else "") + (
        (" Not added - " + "; ".join(failed)) if failed else "")
    subjects = _subjects(teacher)
    table, picker = _docs_table(teacher, subject)
    pick = gr.update(choices=subjects, value=subject)
    return msg.strip(), table, picker, pick, pick, pick, gr.update(value="")


def remove_document(teacher, subject, doc_id):
    if not doc_id:
        raise gr.Error("Choose a document to remove.")
    rag.remove(teacher, subject, doc_id)
    table, picker = _docs_table(teacher, subject)
    return "Document removed.", table, picker


# ------------------------------------------------------------------ handlers: memory
def load_memory(teacher, subject):
    if not teacher or not subject:
        return "", ""
    prefs = store.get_preferences(teacher, store.subject_key(subject))
    pending = len(store.pending_feedback(teacher, store.subject_key(subject)))
    info = f"{len(prefs)} preferences · {pending} ratings waiting to be consolidated"
    return "\n".join(p.text for p in prefs), info


def save_memory(teacher, subject, text):
    if not teacher or not subject:
        raise gr.Error("Choose a subject.")
    memory.edit(teacher, subject, (text or "").splitlines())
    return load_memory(teacher, subject)[1] + " · saved"


async def consolidate_now(teacher, subject):
    if not teacher or not subject:
        raise gr.Error("Choose a subject.")
    await memory.consolidate(teacher, subject)
    return load_memory(teacher, subject)


def forget_subject(teacher, subject, confirm):
    if not confirm:
        raise gr.Error("Tick the box to confirm.")
    memory.forget(teacher, subject)
    return "", "Memory for this subject erased.", False


def toggle_memory(teacher, enabled):
    if teacher:
        store.set_memory_enabled(teacher, bool(enabled))
    return "Memory is on." if enabled else "Memory is off. Ratings are kept but not used."


async def idle_tick():
    """Consolidate pending ratings while nobody is generating."""
    if _BUSY["n"] == 0:
        await memory.consolidate_idle()


# ------------------------------------------------------------------ handlers: settings
def export_data(teacher):
    if not teacher:
        raise gr.Error("Sign in first.")
    path = Path(tempfile.mkdtemp(prefix="comparsa-")) / f"comparsa-{teacher}.json"
    path.write_text(json.dumps(store.export_teacher(teacher), ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8")
    return gr.update(value=str(path), visible=True)


def erase_data(teacher, confirm):
    if not confirm:
        raise gr.Error("Tick the box to confirm.")
    store.erase_teacher(teacher)
    rag.erase_teacher(teacher)
    return ("", gr.update(visible=True), gr.update(visible=False), "",
            "All your data has been erased.", False)


# ------------------------------------------------------------------ layout
def build() -> gr.Blocks:
    cfg = settings.get()
    # Screenshot/demo helper, honoured only in the mock profile.
    auto = os.environ.get("COMPARSA_DEMO_TEACHER", "") if cfg.mock else ""
    if auto:
        store.ensure_teacher(auto)
        store.accept_notice(auto)
    with gr.Blocks(title="COMPARSA", fill_width=True) as app:
        teacher = gr.State(auto)
        current = gr.State(None)

        # ---- sign-in
        with gr.Column(visible=not auto, elem_classes="signin") as signin:
            gr.HTML("<h1>comparsa</h1><p>Co-design university teaching materials with a team of "
                    "AI reviewers that care about quality and fairness.</p>")
            teacher_in = gr.Textbox(label="Your identifier", placeholder="e.g. lecturer-042")
            gr.Markdown(NOTICE, elem_classes="notice")
            accepted = gr.Checkbox(label="I have read this notice", value=False)
            enter = gr.Button("Continue", variant="primary")

        # ---- main
        with gr.Column(visible=bool(auto)) as main:
            who = gr.HTML(_masthead(auto))

            with gr.Tabs():
                # Create
                with gr.Tab("Create"):
                    with gr.Row(equal_height=False):
                        with gr.Column(scale=4, min_width=300), gr.Group():
                            subject = gr.Dropdown(label="Subject", choices=_subjects(auto),
                                                  value=(_subjects(auto) or [None])[0], elem_classes="req",
                                                  info="Required: pick one of your subjects, or type a new one below")
                            new_subject = gr.Textbox(label="New subject",
                                                     info="Only if it is not in the list: type its name (it takes priority)")
                            course = gr.Dropdown(label="Course level", choices=cfg.course_levels,
                                                 value=cfg.course_levels[1])
                            mtype = gr.Dropdown(label="Material", choices=MATERIAL_TYPES, value="problem_set")
                            bloom = gr.Dropdown(label="Cognitive level (Bloom)", choices=BLOOM, value="",
                                                info="Optional")
                            topic = gr.Textbox(label="Topic", placeholder="e.g. Database normalization",
                                               info="Required", elem_classes="req")
                            with gr.Row():
                                language = gr.Textbox(label="Language", value="English", min_width=120)
                                duration = gr.Number(label="Minutes", value=60, precision=0, minimum=5,
                                                     maximum=600, min_width=90)
                            constraints = gr.Textbox(label="Constraints", lines=2,
                                                     placeholder="Anything it must or must not include")
                            notes = gr.Textbox(label="Notes for the team", lines=3)
                            go = gr.Button("Create", variant="primary")
                            need = gr.HTML(elem_classes="need")
                        with gr.Column(scale=7, min_width=420):
                            status = gr.HTML(elem_classes="status")
                            sheet = gr.Markdown(PLACEHOLDER, elem_classes="sheet", container=True)
                            with gr.Accordion("Review notes", open=False):
                                review = gr.Markdown(elem_classes="notes")
                            with gr.Column(visible=False) as cocreate:
                                with gr.Accordion("Edit the text yourself", open=False):
                                    editor = gr.Textbox(show_label=False, lines=16)
                                request = gr.Textbox(label="Ask for a change",
                                                     placeholder="e.g. Add one harder problem on BCNF")
                                with gr.Row():
                                    revise_btn = gr.Button("Apply change")
                                    accept_btn = gr.Button("Accept", variant="primary")
                                downloads = gr.File(label="Download", file_count="multiple", interactive=False)
                            with gr.Column(visible=False) as rating:
                                liked = gr.Radio(["Yes", "No"], label="Did you like it?")
                                improvement = gr.Textbox(label="What would you improve?", lines=2)
                                comment = gr.Textbox(label="Anything else? (optional)", lines=2)
                                send = gr.Button("Send", variant="primary")

                # Library
                with gr.Tab("Library"):
                    gr.Markdown("Documents you add here ground every material in that subject. "
                                "PDF, Word, Markdown and plain text.", elem_classes="quiet")
                    with gr.Row(elem_classes="actions"):
                        lib_subject = gr.Dropdown(label="Subject", choices=_subjects(auto),
                                                  value=(_subjects(auto) or [None])[0], scale=3,
                                                  info="Pick one of your subjects")
                        lib_new = gr.Textbox(label="New subject", scale=3,
                                             info="Only if it is not in the list: type its name (it takes priority)")
                        lib_upload = gr.UploadButton("Add documents", file_count="multiple",
                                                     file_types=sorted(rag.SUPPORTED), variant="primary",
                                                     scale=1)
                    lib_msg = gr.Markdown(elem_classes="quiet")
                    lib_table = gr.HTML(_docs_table(auto, (_subjects(auto) or [""])[0])[0])
                    with gr.Row(elem_classes="actions"):
                        lib_pick = gr.Dropdown(label="Remove a document", scale=3, choices=[
                            (r["filename"], r["doc_id"]) for r in store.list_documents(
                                auto, store.subject_key((_subjects(auto) or [""])[0]))] if auto else [])
                        lib_del = gr.Button("Remove", scale=1)

                # Memory
                with gr.Tab("Memory"):
                    gr.Markdown("What COMPARSA has learned from your ratings, one preference per line. "
                                "It is used only for your own materials in the selected subject.",
                                elem_classes="quiet")
                    mem_subject = gr.Dropdown(label="Subject", choices=_subjects(auto), value=None,
                                              allow_custom_value=False)
                    mem_text = gr.Textbox(label="Preferences", lines=10)
                    mem_info = gr.Markdown(elem_classes="quiet")
                    with gr.Row():
                        mem_save = gr.Button("Save changes", variant="primary")
                        mem_now = gr.Button("Consolidate now")
                    with gr.Row():
                        mem_confirm = gr.Checkbox(label="Erase the memory for this subject", value=False)
                        mem_forget = gr.Button("Erase")

                # Settings
                with gr.Tab("Settings"):
                    gr.Markdown("#### Memory")
                    mem_on = gr.Checkbox(label="Learn from my ratings", value=True)
                    mem_on_msg = gr.Markdown(elem_classes="quiet")
                    gr.Markdown("#### Your data")
                    gr.Markdown(NOTICE.replace("**Before you start.** ", ""), elem_classes="notice")
                    with gr.Row(elem_classes="actions"):
                        exp_btn = gr.Button("Export my data", scale=1)
                        exp_file = gr.File(label="Your data", interactive=False, visible=False, scale=2)
                    with gr.Row(elem_classes="actions"):
                        erase_confirm = gr.Checkbox(label="I want to erase all my data permanently",
                                                    value=False, scale=2)
                        erase_btn = gr.Button("Erase everything", variant="stop", scale=1)
                    erase_msg = gr.Markdown(elem_classes="quiet")
                    gr.Markdown("#### About")
                    gr.Markdown(f"COMPARSA {__version__} · profile `{cfg.profile}` · "
                                + ", ".join(sorted({e.model for e in cfg.endpoints.values()}) or ["no models"]),
                                elem_classes="quiet")
                    out_btn = gr.Button("Sign out", size="sm", elem_classes="signout")

        # ---- wiring
        enter.click(sign_in, [teacher_in, accepted],
                    [teacher, signin, main, who, subject, lib_subject, mem_subject, mem_on],
                    show_progress_on=[teacher_in])
        teacher_in.submit(sign_in, [teacher_in, accepted],
                          [teacher, signin, main, who, subject, lib_subject, mem_subject, mem_on],
                          show_progress_on=[teacher_in])
        out_btn.click(sign_out, None, [teacher, signin, main, who])

        go.click(check_form, [teacher, subject, new_subject, topic], need, show_progress="hidden")
        go.click(create, [teacher, subject, course, mtype, bloom, topic, language, duration, constraints, notes,
                          new_subject],
                 [status, sheet, review, current, editor, cocreate, rating], show_progress_on=[status])
        revise_btn.click(revise, [current, editor, request], [status, sheet, review, current, editor, request],
                         show_progress_on=[status])
        accept_btn.click(accept, [current, editor], [current, sheet, downloads, rating, status],
                         show_progress_on=[status])
        send.click(send_feedback, [current, liked, improvement, comment],
                   [rating, status, liked, improvement, comment], show_progress_on=[status])

        lib_subject.change(_docs_table, [teacher, lib_subject], [lib_table, lib_pick])
        lib_upload.upload(add_documents, [teacher, lib_subject, lib_upload, lib_new],
                          [lib_msg, lib_table, lib_pick, subject, lib_subject, mem_subject, lib_new],
                          show_progress_on=[lib_msg])
        lib_del.click(remove_document, [teacher, lib_subject, lib_pick], [lib_msg, lib_table, lib_pick],
                      show_progress_on=[lib_msg])

        mem_subject.change(load_memory, [teacher, mem_subject], [mem_text, mem_info])
        mem_save.click(save_memory, [teacher, mem_subject, mem_text], [mem_info])
        mem_now.click(consolidate_now, [teacher, mem_subject], [mem_text, mem_info], show_progress_on=[mem_info])
        mem_forget.click(forget_subject, [teacher, mem_subject, mem_confirm], [mem_text, mem_info, mem_confirm],
                         show_progress_on=[mem_info])
        mem_on.input(toggle_memory, [teacher, mem_on], [mem_on_msg])

        exp_btn.click(export_data, [teacher], [exp_file])
        erase_btn.click(erase_data, [teacher, erase_confirm],
                        [teacher, signin, main, who, erase_msg, erase_confirm],
                        show_progress_on=[erase_msg])

        gr.Timer(value=300).tick(idle_tick)
    return app


# Keep the material panel scrolled to the newest text while it streams, unless the reader has
# scrolled up to read; scrolling back to the bottom resumes following.
FOLLOW_JS = """
() => {
  const attach = () => {
    const box = document.querySelector('.sheet');
    if (!box) { setTimeout(attach, 500); return; }
    let follow = true;
    box.addEventListener('scroll', () => {
      follow = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    });
    new MutationObserver(() => { if (follow) box.scrollTop = box.scrollHeight; })
      .observe(box, {childList: true, subtree: true, characterData: true});
  };
  attach();
}
"""


def launch(host: str = "127.0.0.1", port: int = 7860) -> None:
    store.purge_old_feedback(int(settings.get().memory.get("raw_feedback_retention_days", 180)))
    build().queue(default_concurrency_limit=4).launch(
        server_name=host, server_port=port, theme=THEME, css=CSS, js=FOLLOW_JS, footer_links=[],
        show_error=True, favicon_path=None,
    )
