<p align="center">
  <img src="logo/logo.jpg" alt="COMPARSA logo" width="700"/>
</p>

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

You need [Docker](https://docs.docker.com/get-docker/) with Compose v2. Choose **one** option;
all three run the same code and open the same interface at **http://localhost:7860**.
The seven agents are the same in every option; only the models behind them change. Details,
memory settings and the reference variant used in the evaluation study (NVFP4, NVIDIA
Blackwell): [docs/CONFIGURATIONS.md](docs/CONFIGURATIONS.md).

| Option | For | Hardware | Models |
|---|---|---|---|
| 1. `mock` | trying the interface and workflow, reviewing the software | any computer, no GPU | none (simulated agents) |
| 2. `lite` | running COMPARSA for real on a workstation | one NVIDIA GPU with 16 GB | Gemma 4 E4B (FP8) + multilingual-e5-small |
| 3. `full` | the complete three-model architecture | NVIDIA GPU(s) with about 80 GB | Gemma 4 26B-A4B, 12B, E4B (FP8) + multilingual-e5-small; reference variant of the study: `cp .env.reference .env` |

```bash
git clone https://github.com/albertomatilla25/comparsa.git && cd comparsa
```

### Option 1 - mock (no GPU)

```bash
docker compose --profile mock up --build
```

The agents return pre-written replies, so every screen and every step of the workflow can be
explored without any model. Stop with `Ctrl+C`.

### Options 2 and 3 - real models

1. Install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
   (Linux, or Windows with WSL 2).
2. Gemma models are gated. Sign in to huggingface.co and accept the licence on each model page:
   - option 2: [google/gemma-4-E4B-it](https://huggingface.co/google/gemma-4-E4B-it)
   - option 3: the one above and [google/gemma-4-12B-it](https://huggingface.co/google/gemma-4-12B-it)
     (the large model, [RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic),
     is not gated; reference variant: [nvidia/Gemma-4-26B-A4B-NVFP4](https://huggingface.co/nvidia/Gemma-4-26B-A4B-NVFP4))
3. Create a read token at <https://huggingface.co/settings/tokens> and put it in `.env`:
   ```bash
   cp .env.example .env      # then edit HF_TOKEN=...
   # option 3 as in the evaluation study (NVIDIA Blackwell): cp .env.reference .env
   ```
4. Start:
   ```bash
   docker compose --profile lite up --build      # option 2
   docker compose --profile full up --build      # option 3
   ```

The first run downloads the weights to `./models` (about 16 GB for option 2), then
waits until every model server reports healthy before starting the interface; later runs start
from the local copy. At inference time the model servers run offline: no text leaves the machine.

If a model cannot be downloaded the `models-*` step stops with an explanation (licence not
accepted, missing token, no network). Check progress with `docker compose --profile lite logs -f`.

### Without Docker

```bash
pip install -r requirements.txt
COMPARSA_PROFILE=mock python -m comparsa ui        # interface, no GPU needed
COMPARSA_PROFILE=mock python -m comparsa demo      # one co-design cycle in the terminal
pytest -q                                          # test suite (mock profile)
```

If Docker fails, or you have no NVIDIA GPU, the models can also be served by hand with vLLM or
by any OpenAI-compatible server (Ollama, LM Studio, a cloud API): step-by-step commands in
[Manual installation](docs/CONFIGURATIONS.md#manual-installation-without-docker), and a
[troubleshooting table](docs/CONFIGURATIONS.md#troubleshooting) for the usual failures.
`python -m comparsa download --profile lite` fetches the weights of a profile into the Hugging Face cache.

![Create screen](docs/screenshots/create.png)

## Using COMPARSA

Step-by-step guide for lecturers (sign in, subjects and documents, creating, reviewing,
rating, memory, data rights): [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Command line

```bash
python -m comparsa ingest TEACHER "Software Systems Design" notes.pdf slides.docx
python -m comparsa consolidate TEACHER "Software Systems Design"
python -m comparsa export TEACHER > my-data.json
python -m comparsa erase TEACHER
```

## Licence

MIT. Model weights are not distributed and remain under their own licences.
