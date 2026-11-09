# COMPARSA

**CO-design Multi-agent Platform for Academic Responsible Shared Authoring.**

In Cádiz, a *comparsa* is a carnival ensemble: many distinct voices building one piece together.
COMPARSA applies that idea to university teaching materials. A lecturer and seven AI agents
co-author problem sets, exam questions, case studies, lab guides, rubrics, reading guides and
lecture outlines for any subject, grounded in the lecturer's own documents and reviewed for
both pedagogical quality and ethics before the lecturer sees them.

## How it works

```
brief ─► intake ─► [subject documents + teacher memory] ─► generator
      ─► (pedagogical reviewer ‖ ethics agent) ─► integrator ─► teacher
teacher ─► edit / request changes (back to both reviewers) / accept ─► rating ─► memory curator
```

| Agent | Role |
|---|---|
| intake | Normalizes the request (subject, course level, optional Bloom level, material type) |
| generator | Writes the draft, grounded in the subject's documents and the teacher's preferences |
| pedagogical reviewer | Disciplinary accuracy, level and Bloom fit, clarity |
| ethics agent | Fairness, non-discrimination, cultural sensitivity, accessibility, transparency and integrity, pedagogical alignment |
| integrator | Applies both reviews and the teacher's requests; keeps a change log |
| tagger | Titles the material |
| memory curator | Turns end-of-material feedback into a short list of preferences |

The two reviews run concurrently, so the ethics review adds no wall-clock time when reviewers
are served by separate model instances.

**Memory.** After each material the teacher answers *Did you like it?* and *What would you
improve?*. The memory curator consolidates the answers into preferences scoped to that teacher
and that subject (there is no global memory). Learning is in-context: no model is retrained.

**Privacy.** GDPR is applied as the baseline for every user: local inference by default,
pseudonymous identifiers, scrubbing of direct identifiers, and access, rectification, export
and erasure of all stored data from the interface or the CLI.

## Quick start

```bash
pip install -r requirements.txt
COMPARSA_PROFILE=mock python -m comparsa ui        # web interface at http://127.0.0.1:7860, no GPU needed
COMPARSA_PROFILE=mock python -m comparsa demo      # one co-design cycle in the terminal
pytest -q                                          # test suite (mock profile)
```

![Create screen](docs/screenshots/create.png)

With Docker:

```bash
docker compose --profile mock up    # demo, no GPU
docker compose --profile lite up    # one consumer GPU
docker compose --profile full up    # DGX Spark-class host
```

Any OpenAI-compatible server (vLLM, Ollama, LM Studio, a cloud API) can be used by setting
`COMPARSA_LARGE_URL`, `COMPARSA_LARGE_MODEL` (and `MEDIUM`, `SMALL`, `EMBED`) - see
`config/comparsa.yaml`.

## Command line

```bash
python -m comparsa ingest TEACHER "Software Systems Design" notes.pdf slides.docx
python -m comparsa consolidate TEACHER "Software Systems Design"
python -m comparsa export TEACHER > my-data.json
python -m comparsa erase TEACHER
```

## Licence

MIT. Model weights are not distributed and remain under their own licences.
