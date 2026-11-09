# COMPARSA configurations

COMPARSA ships as one code base and one `docker-compose.yml`. The same seven agents run in
every configuration; what changes is which language model serves each agent. A reader picks
one of three options according to the hardware available.

| | Option 1 - `mock` | Option 2 - `lite` | Option 3 - `full` |
|---|---|---|---|
| Purpose | try and review the software | run it for real on a workstation | the complete three-model architecture |
| Hardware | any computer, no GPU | one NVIDIA GPU, 16 GB VRAM | NVIDIA GPU(s) with about 80 GB or more |
| Operating system | Linux, Windows, macOS | Linux, or Windows with WSL 2 | Linux |
| Language models | none (pre-written replies) | 1 | 3 |
| Embedding model | none (hashed vectors) | multilingual-e5-small | multilingual-e5-small |
| Hugging Face token | no | yes | yes |
| Command | `docker compose --profile mock up --build` | `docker compose --profile lite up --build` | `docker compose --profile full up --build` |

All three open the same interface at <http://localhost:7860>.

> Figures marked *(provisional)* are estimates that will be replaced by measurements taken
> during validation (roadmap, phase 3).

## Agents and model roles

Agents are logical roles: a system prompt plus sampling parameters, defined in
`comparsa/agents.py` and `config/comparsa.yaml`. Each agent is mapped to a *role*
(`large`, `medium`, `small`), and each profile maps roles to model servers.

| Agent | Role | Option 1 | Option 2 | Option 3 |
|---|---|---|---|---|
| intake | small | pre-written reply | Gemma 4 E4B | Gemma 4 E4B |
| generator | large | pre-written reply | Gemma 4 E4B | Gemma 4 26B-A4B |
| pedagogical reviewer | medium | pre-written reply | Gemma 4 E4B | Gemma 4 12B |
| ethics agent | large | pre-written reply | Gemma 4 E4B | Gemma 4 26B-A4B |
| integrator | large | pre-written reply | Gemma 4 E4B | Gemma 4 26B-A4B |
| tagger | small | pre-written reply | Gemma 4 E4B | Gemma 4 E4B |
| memory curator | large | pre-written reply | Gemma 4 E4B | Gemma 4 26B-A4B |

The mapping is changed in the `agents:` section of `config/comparsa.yaml`, without code changes.
The pedagogical and ethics reviews are always launched concurrently. They add no wall-clock
time only when the two reviewers are served by separate model instances (option 3); in
option 2 they share one model and one GPU.

## Option 1 - mock

| Service | What it does |
|---|---|
| `app-mock` | web interface and orchestrator, `COMPARSA_PROFILE=mock` |

No model is loaded and nothing is downloaded. Agents return pre-written replies, while the
orchestrator, subject document retrieval, teacher memory, privacy operations, storage and the
interface run for real. This is the configuration used by the test suite and the CI.

## Option 2 - lite

| Service | Model | Precision | Context | GPU memory share |
|---|---|---|---|---|
| `models-lite` | downloads the two models below, then exits | | | |
| `lite-llm` (`comparsa-lite`, port 8001) | `google/gemma-4-E4B-it` | FP8 (quantized on load), text only | `LITE_CTX`, default 16,384 tokens; 4 concurrent sequences | `LITE_GPU_UTIL`, default 0.80 |
| `embed-lite` (port 8004) | `intfloat/multilingual-e5-small` (pinned revision) | native | 512 tokens | 0.05 |
| `app-lite` | web interface; starts when both servers are healthy | | | |

- One model serves every agent. FP8 roughly halves the weights so that model and context
  cache fit in 16 GB *(provisional)*; `--language-model-only` skips the vision encoder, which
  COMPARSA does not use.
- FP8 runs natively on Ada (compute capability 8.9) and newer GPUs. Validation target: RTX
  4080 SUPER, 16 GB.

## Option 3 - full

| Service | Model | Precision | Context | GPU memory share |
|---|---|---|---|---|
| `models-full` | downloads the four models below, then exits | | | |
| `large` (`comparsa-large`, port 8001) | `google/gemma-4-26B-A4B-it` | FP8 | `LARGE_CTX`, default 32,768 | `LARGE_GPU_UTIL`, default 0.40 |
| `medium` (`comparsa-medium`, port 8002) | `google/gemma-4-12B-it` | FP8 | `MEDIUM_CTX`, default 32,768 | `MEDIUM_GPU_UTIL`, default 0.25 |
| `small` (`comparsa-small`, port 8003) | `google/gemma-4-E4B-it` | FP8 | 8,192 | `SMALL_GPU_UTIL`, default 0.15 |
| `embed` (port 8004) | `intfloat/multilingual-e5-small` | native | 512 | `EMBED_GPU_UTIL`, default 0.03 |
| `app-full` | web interface; starts when the four servers are healthy | | | |

All text models run with `--language-model-only`, `--reasoning-parser gemma4` (any reasoning
the model emits is kept out of the material) and up to 8 concurrent sequences. The embedding
server uses mean pooling, the pooling multilingual-e5 was trained with. The default
memory shares assume one GPU with about 80 GB or more *(provisional)*; on a single GPU the
four shares must add up to less than 1.0. Each share must hold the model weights, the
activation peak and the context cache; a server that stops with "No available memory for the
cache blocks" needs a larger share. On the DGX Spark, 0.10 was not enough for Gemma 4 E4B in FP8
(negative cache memory at start-up), hence 0.14 in the reference variant.

### Reference variant (evaluation study)

The study reported in the paper used the 26B model in NVFP4, which needs an NVIDIA Blackwell
GPU (DGX Spark, B-series). To reproduce that configuration, add to `.env`:

```bash
LARGE_MODEL=nvidia/Gemma-4-26B-A4B-NVFP4
LARGE_QUANT=modelopt
LARGE_GPU_UTIL=0.30
MEDIUM_GPU_UTIL=0.22
SMALL_GPU_UTIL=0.14
EMBED_GPU_UTIL=0.03
VLLM_IMAGE=vllm/vllm-openai@sha256:e4f88a835143cd22aee2397a26ec6bb80b3a4a6fe0c882bcbc63822904766089
```

The downloader then fetches the NVFP4 model instead of the FP8 one. Everything else is
identical to the default option 3.

## Common behaviour of options 2 and 3

0. **Material length.** The generator and the integrator have no output cap: a material is
   bounded only by the context length of the model. The integrator reads the draft and the two
   reviews and rewrites the whole material, so the longest material is a little under half the
   context (about 7,000 tokens in option 2 and 15,000 in option 3 with the defaults). The
   reviewers read the whole material too, which is why the medium model has the same context.

1. **Download.** `models-lite` / `models-full` run `python -m comparsa download --profile ...`
   and store the weights in `./models` (Hugging Face cache layout). Models already present are
   skipped. On failure the step stops with the cause: licence not accepted, missing or wrong
   `HF_TOKEN`, or no access to huggingface.co. The model servers start only if the download
   completed successfully.
2. **Offline inference.** Model servers run with `HF_HUB_OFFLINE=1`: they read weights from
   `./models` only, and no text sent to the agents leaves the machine.
3. **Start-up order.** Model servers start one after another (option 3: large, medium, small,
   embeddings; option 2: model, embeddings). vLLM sizes its context cache from the memory that
   is free when it starts, so concurrent start-up on shared memory (e.g. DGX Spark) can leave a
   server without cache and make it fail. Each server reports `/health`; the next one, and
   finally the interface, start only when it is healthy (first load may take several minutes
   per model; the limit is 30 minutes each).
4. **Networking.** Services talk over a private Compose network; only the interface is
   published, on `127.0.0.1:${COMPARSA_PORT:-7860}`. Model servers are not reachable from
   outside the host.
5. **Compiled kernels.** vLLM compiles each model the first time it starts (`torch.compile`).
   The result is kept in the `vllm-cache` volume, so later starts skip the compilation and its
   memory peak. On the DGX Spark that peak, counted against the small model's share, left it
   without context cache on the first start of every new container; its cache is therefore
   fixed in bytes (`SMALL_KV_BYTES`, 3 GiB) rather than inferred from free memory.
6. **Data.** Teacher data (SQLite database and subject indexes) lives in the `comparsa-data`
   volume and is independent of the option chosen. `docker compose down -v` deletes it.

## Using a model server you already run

Machines without an NVIDIA GPU (e.g. Apple Silicon, AMD) can run COMPARSA with any
OpenAI-compatible server, such as Ollama or LM Studio, without Docker:

```bash
pip install -r requirements.txt
export COMPARSA_PROFILE=lite
export COMPARSA_LARGE_URL=http://localhost:11434/v1  COMPARSA_LARGE_MODEL=<model>
export COMPARSA_MEDIUM_URL=$COMPARSA_LARGE_URL       COMPARSA_MEDIUM_MODEL=<model>
export COMPARSA_SMALL_URL=$COMPARSA_LARGE_URL        COMPARSA_SMALL_MODEL=<model>
export COMPARSA_EMBED_URL=<embeddings endpoint>      COMPARSA_EMBED_MODEL=<embedding model>
python -m comparsa ui
```

This route is supported but not part of the validated configurations.

## Environment variables

| Variable | Options | Default | Meaning |
|---|---|---|---|
| `HF_TOKEN` | 2, 3 | empty | Hugging Face read token (gated Gemma models) |
| `COMPARSA_PORT` | all | 7860 | port of the interface on the host |
| `VLLM_IMAGE` | 2, 3 | `vllm/vllm-openai:v0.25.1` | model server image |
| `LITE_GPU_UTIL` | 2 | 0.80 | GPU memory share of the lite model |
| `LITE_CTX` | 2 | 16384 | context length of the lite model |
| `LARGE_CTX`, `MEDIUM_CTX` | 3 | 32768 | context length of the large and medium models |
| `LARGE_MODEL` | 3 | `google/gemma-4-26B-A4B-it` | repository of the large model |
| `LARGE_QUANT` | 3 | `fp8` | quantization of the large model (`modelopt` for NVFP4) |
| `LARGE_GPU_UTIL`, `MEDIUM_GPU_UTIL`, `SMALL_GPU_UTIL`, `EMBED_GPU_UTIL` | 3 | 0.40, 0.25, 0.15, 0.03 | GPU memory share per server |
| `COMPARSA_PROFILE` | without Docker | `mock` | `mock`, `lite` or `full` |
| `COMPARSA_<ROLE>_URL`, `COMPARSA_<ROLE>_MODEL` | without Docker | see `config/comparsa.yaml` | endpoint per role (`LARGE`, `MEDIUM`, `SMALL`, `EMBED`) |
| `SMALL_KV_BYTES` | 3 | 3221225472 | context cache of the small model, in bytes |
| `COMPARSA_DATA_DIR` | all | `data` (`/data` in Docker) | database and indexes |

## Open items (phase 3)

- Measure VRAM use, download size and start-up time of options 2 and 3.
- Confirm that the `v0.25.1` vLLM image is published for both linux/amd64 and linux/arm64.
- Confirm the repository name of the FP8 base model (`google/gemma-4-26B-A4B-it`).
- Pin model revisions (only the embedding model is pinned).
- Confirm which model served the ethics agent in the evaluation study, and align the reference
  variant if it differs.
