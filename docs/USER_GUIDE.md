# COMPARSA user guide

This guide is for lecturers using COMPARSA in the browser. To install and start it, see the
[README](../README.md); for the hardware options, see [CONFIGURATIONS.md](CONFIGURATIONS.md).

COMPARSA has four screens, shown as tabs at the top: **Create**, **Library**, **Memory** and
**Settings**. A typical first session follows the order of this guide: sign in, create a
subject and add its documents, create a material, review it, accept it and rate it.

> In the `mock` option the agents return pre-written example replies, whatever you ask for.
> Everything else (subjects, documents, memory, export and erasure) works as in the other options.

## 1. Sign in

1. In **Your identifier**, type a pseudonym of 3-32 characters (letters, numbers, `.`, `-`,
   `_`), for example `lecturer-042`. Do not use your name or e-mail address.
2. The first time, read the notice and tick **I have read this notice**.
3. Click **Continue**.

Use the same identifier next time to find your subjects, documents, materials and memory.
COMPARSA uses pseudonymous identifiers without built-in password authentication.
It is intended for local use or trusted environments. Shared deployments require
external authentication and access controls. Do not expose the application
directly to the public Internet.

## 2. Create a subject and add its documents (Library)

Documents are optional but recommended: the agents ground every material in the documents of
its subject (lecture notes, slides, syllabus). Supported formats: PDF, Word (.docx),
Markdown and plain text.

1. Open **Library**.
2. Choose the subject in **Subject**. For a **new** subject, type its name in **New subject**,
   for example `Software Systems Design`; there is nothing else to confirm. If both fields are
   filled, **New subject** is used. After the upload the subject appears in the list.
3. Click **Add documents** and choose one or more files.
4. The message under the subject confirms each file and the number of parts it was split
   into, for example `Added Unit-3.pdf (37 parts).` The table lists the subject's documents.

From then on the subject appears in the **Subject** lists of Create, Library and Memory.

- **Remove a document:** pick it in **Remove a document** and click **Remove**.
- **Copies are detected by their text, not their name:** a file whose text is already in the
  subject is not added again, and the message says which document it duplicates (for example
  `Already in this subject, not added again: Unit-4.pdf (same text as Unit-3.pdf).`).
- **Replace a document:** add the new version; a file with exactly the same text is not
  duplicated.
- **Scanned PDFs** have no text to read. Export them with a text layer (OCR) first.
- Documents are scoped to a subject and a lecturer identifier.
  This logical separation does not replace authentication or access control.

## 3. Create a material (Create)

1. Open **Create** and fill in the form:
   - **Subject**: pick the subject, or type a new one in **New subject** (it takes priority).
   - **Course level**: from 1st-year undergraduate to Doctoral.
   - **Material**: problem set, exam questions, case study, lab guide, rubric, reading guide or
     lecture outline.
   - **Cognitive level (Bloom)**: optional; leave *Not specified* if it does not apply.
   - **Topic** (required), for example `Strategy pattern`.
   - **Language** of the material and **Minutes** of class time.
   - **Constraints** (optional): rules the material must follow, e.g. "no code longer than 20
     lines".
   - **Notes for the team** (optional): anything else, in your own words.
2. Click **Create**. The status line shows each stage while the draft is written live:
   reading the request, consulting your documents and preferences, drafting, reviewing (the
   pedagogical and ethics reviews run at the same time) and applying the reviews.
3. When it finishes, the material appears with two collapsible sections:
   - **Review notes**: what the pedagogical reviewer and the ethics agent found, and the change
     log of what was corrected.
   - **Edit the text yourself**: the full text, editable.

With real models, creating a material takes from tens of seconds to a few minutes, depending
on the option and the material.

## 4. Review, change and accept

- **Edit the text yourself** to make direct changes.
- **Ask for a change** to have the team do it (e.g. "add a harder final problem"), then click
  **Apply change**. The new version goes through both reviewers again.
- When you are satisfied, click **Accept**. Your edits are kept, and **Download** offers the
  material as Word (.docx) and Markdown.

## 5. Rate the material

After accepting, answer:

- **Did you like it?** Yes or No.
- **What would you improve?** e.g. "Start with a worked example".
- **Anything else? (optional)**

Click **Send**. Every few ratings in the same subject (three by default) the memory curator
turns them into short preferences, which the agents follow in your next materials of that
subject. Ratings in one subject never affect another subject or another lecturer.

## 6. Memory

1. Open **Memory** and pick a **Subject**.
2. **Preferences** shows what COMPARSA has learnt for that subject, one per line.
   - Edit or delete lines and click **Save changes**.
   - **Consolidate now** turns pending ratings into preferences without waiting.
   - To start again, tick **Erase the memory for this subject** and click **Erase**.

Preferences are only about materials (e.g. "Keep scenarios short"). Names, e-mail addresses,
phone numbers and links are removed from ratings before they are stored.

## 7. Settings and your data

- **Learn from my ratings**: switch memory on or off. When off, ratings are still stored but
  not used.
- **Export my data**: downloads a JSON file with everything stored under your identifier.
- **Erase everything**: tick **I want to erase all my data permanently** and click the button.
  Materials, documents, ratings and memory are deleted and you are signed out.
- **Sign out**: returns to the sign-in screen.

## Troubleshooting

| What you see | What to do |
|---|---|
| "Choose a subject, or type a new one…" when adding documents or creating | Pick a subject in **Subject**, or type its name in **New subject**, then try again |
| A file is reported as "Not added" | Check the format (PDF, .docx, .md, .txt); scanned PDFs need OCR |
| "Write the topic of the material." | Fill in **Topic** before clicking **Create** |
| "Something went wrong: …" while creating | A model server failed or did not answer; the message says why. Try again, or ask the administrator to check the server logs |
| Creating takes very long the first time | Model servers may still be loading; wait and try again |
| The material ignores your preferences | Check **Memory** for that subject and that **Learn from my ratings** is on |
