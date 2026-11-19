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
  cache fit in 16 GB (measured, see "Measurements" below); `--language-model-only` skips the vision encoder, which
  COMPARSA does not use.
- `--enforce-eager`: without it, the compilation step (`torch.compile`) asks for a temporary
  5.25 GiB block that does not fit next to the weights on a 16 GB GPU (measured on the RTX
  4080 SUPER: out of memory at start-up). Eager mode skips that step and the CUDA graphs, at
  the cost of somewhat slower generation.
- No `--reasoning-parser` in option 2: with the small model and streaming, vLLM 0.25.1 returned
  the whole answer in the `reasoning` field and the application received an empty text
  (measured). Without the parser the answer arrives as normal content. The client also falls
  back to that field if a server does it anyway.
- FP8 runs natively on Ada (compute capability 8.9) and newer GPUs. Validation target: RTX
  4080 SUPER, 16 GB.

## Option 3 - full

| Service | Model | Precision | Context | GPU memory share |
|---|---|---|---|---|
| `models-full` | downloads the four models below, then exits | | | |
| `large` (`comparsa-large`, port 8001) | `RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic` | FP8 (pre-quantized) | `LARGE_CTX`, default 32,768 | `LARGE_GPU_UTIL`, default 0.40 |
| `medium` (`comparsa-medium`, port 8002) | `google/gemma-4-12B-it` | FP8 | `MEDIUM_CTX`, default 32,768 | `MEDIUM_GPU_UTIL`, default 0.25 |
| `small` (`comparsa-small`, port 8003) | `google/gemma-4-E4B-it` | FP8 | 8,192 | `SMALL_GPU_UTIL`, default 0.15 |
| `embed` (port 8004) | `intfloat/multilingual-e5-small` | native | 512 | `EMBED_GPU_UTIL`, default 0.03 |
| `app-full` | web interface; starts when the four servers are healthy | | | |

All text models run with `--language-model-only`, `--reasoning-parser gemma4` (any reasoning
the model emits is kept out of the material) and up to 8 concurrent sequences. The embedding
server uses mean pooling, the pooling multilingual-e5 was trained with.

The large model is downloaded **already quantized to FP8** (Red Hat's FP8-Dynamic export of
`google/gemma-4-26B-A4B-it`, in the compressed-tensors format). Converting the original 16-bit
checkpoint (48 GiB) to FP8 while loading was measured to fail on the DGX Spark: the engine
process was stopped during loading and the server restarted in a loop. The 12B and E4B models
are small enough to be converted at start-up (`--quantization fp8`). The default
memory shares assume one GPU with about 80 GB or more *(provisional)*; on a single GPU the
four shares must add up to less than 1.0. Each share must hold the model weights, the
activation peak and the context cache; a server that stops with "No available memory for the
cache blocks" needs a larger share. On the DGX Spark, 0.10 was not enough for Gemma 4 E4B in FP8
(negative cache memory at start-up), hence 0.14 in the reference variant.

### Reference variant (evaluation study)

The study reported in the paper used the 26B model in NVFP4, which needs an NVIDIA Blackwell
GPU (DGX Spark, B-series). The repository includes that configuration ready to use, so
nothing has to be pasted by hand:

```bash
cp .env.reference .env        # then fill in HF_TOKEN
docker compose --profile full up -d
```

`.env.reference` sets `LARGE_MODEL=nvidia/Gemma-4-26B-A4B-NVFP4`, `LARGE_REVISION=main`,
`LARGE_QUANT=modelopt`, the memory shares 0.30 / 0.22 / 0.14 / 0.03 and the vLLM image digest
of the study. To check what will run before starting:
`docker compose --profile full config | grep -iE "gemma-4-26b"`.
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

## Manual installation (without Docker)

Use this route if Docker fails on your machine, if you have no NVIDIA GPU, or if you prefer to
control each piece. COMPARSA is a plain Python application; the model servers are ordinary
OpenAI-compatible HTTP servers that you start yourself.

### M1. The application only (mock, no GPU)

```bash
git clone https://github.com/albertomatilla25/comparsa.git && cd comparsa
python3 -m venv .venv && source .venv/bin/activate      # Python 3.11 or newer
pip install -r requirements.txt
COMPARSA_PROFILE=mock python -m comparsa ui              # http://localhost:7860
```

### M2. Real models with vLLM (NVIDIA GPU, Linux)

The commands below are the ones `docker-compose.yml` runs, without the container.

```bash
pip install vllm==0.25.1                                 # same version as the Docker image
export HF_TOKEN=<your token>                             # gated Gemma models
python -m comparsa download --profile lite               # or: --profile full
```

**Option 2 (lite)** - one 16 GB GPU. Start each command in its own terminal, in this order
(wait until the first reports `Application startup complete` before starting the second):

```bash
vllm serve google/gemma-4-E4B-it --revision 4ecc2ba63bcac23ba4a767fc87025b1450f84c9c --served-model-name comparsa-lite --quantization fp8 \
  --enforce-eager --language-model-only --max-model-len 16384 --max-num-seqs 4 \
  --gpu-memory-utilization 0.80 --host 127.0.0.1 --port 8001

vllm serve intfloat/multilingual-e5-small --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 \
  --served-model-name multilingual-e5-small --runner pooling \
  --pooler-config '{"pooling_type":"MEAN","use_activation":true}' \
  --max-model-len 512 --max-num-seqs 32 --gpu-memory-utilization 0.05 \
  --host 127.0.0.1 --port 8004

COMPARSA_PROFILE=lite python -m comparsa ui
```

**Option 3 (full)** - about 80 GB of GPU memory in total. Same rule: one server at a time, in
this order, because each one sizes its cache from the memory left by the previous ones.

```bash
vllm serve RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic --served-model-name comparsa-large --quantization compressed-tensors \
  --language-model-only --max-model-len 32768 --reasoning-parser gemma4 --max-num-seqs 8 \
  --gpu-memory-utilization 0.40 --host 127.0.0.1 --port 8001

vllm serve google/gemma-4-12B-it --revision 43c9d014b231474fa7212dbb48a762566c2b255d --served-model-name comparsa-medium --quantization fp8 \
  --language-model-only --max-model-len 32768 --reasoning-parser gemma4 --max-num-seqs 8 \
  --gpu-memory-utilization 0.25 --host 127.0.0.1 --port 8002

vllm serve google/gemma-4-E4B-it --revision 4ecc2ba63bcac23ba4a767fc87025b1450f84c9c --served-model-name comparsa-small --quantization fp8 \
  --language-model-only --max-model-len 8192 --max-num-seqs 8 --gpu-memory-utilization 0.15 \
  --kv-cache-memory-bytes 3221225472 --host 127.0.0.1 --port 8003

vllm serve intfloat/multilingual-e5-small --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 \
  --served-model-name multilingual-e5-small --runner pooling \
  --pooler-config '{"pooling_type":"MEAN","use_activation":true}' \
  --max-model-len 512 --max-num-seqs 32 --gpu-memory-utilization 0.03 \
  --host 127.0.0.1 --port 8004

COMPARSA_PROFILE=full python -m comparsa ui
```

The default endpoints of `config/comparsa.yaml` are exactly these ports, so no further variable
is needed. For the NVFP4 reference variant, replace the first command's model by
`nvidia/Gemma-4-26B-A4B-NVFP4` and `--quantization compressed-tensors` by `--quantization modelopt`
(NVIDIA Blackwell only). If a server stops with a negative cache size, lower the
`--gpu-memory-utilization` of the servers that were started before it or raise its own.
Check any server with `curl http://127.0.0.1:8001/health`.

### M3. Any OpenAI-compatible server (Ollama, LM Studio, llama.cpp, a cloud API)

COMPARSA only needs a chat endpoint and an embeddings endpoint. In the `lite` profile all three
chat roles may point to the same model:

```bash
export COMPARSA_PROFILE=lite
export COMPARSA_LARGE_URL=http://localhost:11434/v1   COMPARSA_LARGE_MODEL=<chat model>
export COMPARSA_MEDIUM_URL=$COMPARSA_LARGE_URL        COMPARSA_MEDIUM_MODEL=$COMPARSA_LARGE_MODEL
export COMPARSA_SMALL_URL=$COMPARSA_LARGE_URL         COMPARSA_SMALL_MODEL=$COMPARSA_LARGE_MODEL
export COMPARSA_EMBED_URL=http://localhost:11434/v1   COMPARSA_EMBED_MODEL=<embedding model>
python -m comparsa ui
```

**Ollama example** (Linux, macOS or Windows; no NVIDIA GPU required, slower on CPU):

```bash
ollama pull <chat model>        # a Gemma 4 E4B-class model; look up the exact tag with `ollama search gemma4`
ollama pull bge-m3              # multilingual embeddings
```

then use those two names in `COMPARSA_LARGE_MODEL` (and MEDIUM, SMALL) and `COMPARSA_EMBED_MODEL`.
Changing the embedding model is safe: each subject index records the model that built it and is
re-embedded automatically the next time it is used.

> **Status.** M1 is covered by the test suite. M2 repeats the validated Docker commands outside
> the container but has not been run that way. M3 (including the Ollama example) has not been
> validated; it is offered as a fallback, and results depend on the chat model chosen.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `large` restarts in a loop with `Engine core initialization failed ... Failed core proc(s): {}` right after `Starting to load model` | The process was stopped for lack of memory while loading (on unified memory, e.g. DGX Spark, 16-bit weights converted at start-up do not fit) | Use the defaults of this version (pre-quantized FP8) or `.env.reference`; check with `docker compose --profile full config \| grep -iE "gemma-4-26b"`. `dmesg -T \| grep -i "killed process"` confirms it |
| The reference variant does not start; the log still shows `google/gemma-4-26B-A4B-it` | The variant lines were not read from `.env` (e.g. pasted with leading spaces) | `cp .env.reference .env`, fill in `HF_TOKEN`, start again |
| `models-*` stops with "access denied" | Gemma licence not accepted, or `HF_TOKEN` missing or from another account | Accept the licence at huggingface.co on the page of each model, create a read token, put it in `.env`, run `docker compose --profile <p> up` again |
| `models-*` stops with "could not be reached" | No access to huggingface.co (proxy, firewall) | Download on another machine (`python -m comparsa download`) and copy the contents of `~/.cache/huggingface` into `./models` |
| `could not select device driver "nvidia"` | NVIDIA Container Toolkit missing | Install it and test `docker run --rm --gpus all ubuntu nvidia-smi -L`; if that fails use manual installation M2 or M3 |
| `exec format error` / no matching platform | The vLLM image is not published for your CPU architecture | Check with `uname -m`; use M2 (pip) or M3 |
| A model server exits with a negative or tiny cache ("available KV cache memory") | Not enough free GPU memory for its share | Lower `LITE_CTX` / `*_CTX`, lower the share of other servers in `.env`, close other GPU programs; see "Environment variables" |
| CUDA out of memory in option 2 while compiling (`InductorError: OutOfMemoryError`) | Compilation needs a temporary block that does not fit in 16 GB | Already avoided by `--enforce-eager` in this version; if you removed it, put it back |
| CUDA out of memory in option 2 for another reason | Another process is using the GPU | `nvidia-smi`; stop it, or set `LITE_GPU_UTIL=0.70` |
| First start takes many minutes | Download plus `torch.compile` | Normal; follow `docker compose --profile <p> logs -f`. Later starts are faster |
| Interface opens but every action fails | The model servers are not healthy | `docker compose --profile <p> ps`; read the log of the service that is not `healthy` |
| Page cannot be reached from another computer | The interface listens on `127.0.0.1` only | Use an SSH tunnel (`ssh -L 7860:localhost:7860 user@host`) |
| Reset everything | | `docker compose --profile <p> down` (keeps data); add `-v` to also delete teacher data |

## Environment variables

| Variable | Options | Default | Meaning |
|---|---|---|---|
| `HF_TOKEN` | 2, 3 | empty | Hugging Face read token (gated Gemma models) |
| `COMPARSA_PORT` | all | 7860 | port of the interface on the host |
| `VLLM_IMAGE` | 2, 3 | `vllm/vllm-openai:v0.25.1` | model server image |
| `LITE_GPU_UTIL` | 2 | 0.80 | GPU memory share of the lite model |
| `LITE_CTX` | 2 | 16384 | context length of the lite model |
| `LARGE_CTX`, `MEDIUM_CTX` | 3 | 32768 | context length of the large and medium models |
| `LARGE_MODEL` | 3 | `RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic` | repository of the large model |
| `LARGE_REVISION` | 3 | `main` | revision of the large model |
| `LARGE_QUANT` | 3 | `compressed-tensors` | quantization format of the large model (`modelopt` for NVFP4) |
| `LARGE_GPU_UTIL`, `MEDIUM_GPU_UTIL`, `SMALL_GPU_UTIL`, `EMBED_GPU_UTIL` | 3 | 0.40, 0.25, 0.15, 0.03 | GPU memory share per server |
| `COMPARSA_PROFILE` | without Docker | `mock` | `mock`, `lite` or `full` |
| `COMPARSA_<ROLE>_URL`, `COMPARSA_<ROLE>_MODEL` | without Docker | see `config/comparsa.yaml` | endpoint per role (`LARGE`, `MEDIUM`, `SMALL`, `EMBED`) |
| `SMALL_KV_BYTES` | 3 | 3221225472 | context cache of the small model, in bytes |
| `COMPARSA_DATA_DIR` | all | `data` (`/data` in Docker) | database and indexes |

## Measurements

**Option 2 (lite)** - NVIDIA GeForce RTX 4080 SUPER (16 GB), x86_64, Docker 29.9 / Compose 5.7,
vLLM 0.25.1, 10 November 2026:

| Item | Measured |
|---|---|
| Downloaded weights (`./models`, E4B in BF16 + embeddings) | 16 GB |
| First-run download (`models-lite`) | about 2 min 12 s on the test network |
| vLLM image pull (linux/amd64) | about 2 min |
| GPU memory in use with both servers up | 14.1 of 16.4 GiB |
| KV cache of the language model | 1.38 GiB = 64,916 tokens; 3.96 requests of 16,384 tokens in parallel |
| Start-up with weights already downloaded | 11 to 53 s (servers healthy) |
| Generation speed (`--enforce-eager`) | about 55 tokens/s, first token after 1.5 s |

**Option 3 (full)** - NVIDIA DGX Spark (GB10, 121 GiB unified memory, arm64), NVFP4 reference
variant: cold start in 10 min 56 s, about 95 GiB in use, no restarts.

## Open items (phase 3)

- Validate the default FP8 path of option 3 (pre-quantized 26B) and pin its revision.
- Validate the manual routes M2 and M3 on a machine without Docker.
- Confirm which model served the ethics agent in the evaluation study, and align the reference
  variant if it differs.
