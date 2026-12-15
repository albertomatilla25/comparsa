# Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Core in English: configurable backends (full/lite/mock), 7 agents, university brief (course level, optional Bloom, material types), per-subject RAG with PDF/DOCX/MD ingestion, per-teacher/per-subject memory with curator, GDPR operations, DOCX export, CLI, tests, Docker profiles, CI | done (v0.1.0) |
| 2 | Gradio UI with custom theme (Create, Library, Memory, Settings), streaming, first-use privacy notice, idle-time consolidation | done (v0.2.0) |
| 2.1 | Single compose file for the three options (mock, lite, full): automatic model download with clear errors for gated models, healthchecks, bridge network (Docker Desktop compatible), offline inference, configurable vLLM image, Docker job in CI | done (v0.2.1) |
| 2.2 | Lite in FP8 and text-only (fits 16 GB GPUs); full runs on any NVIDIA GPU with enough memory (FP8), NVFP4 kept as the reference variant via `.env`; GPU memory shares configurable; model servers named by role; docs/CONFIGURATIONS.md | done (v0.2.2) |
| 2.5 | Validation findings: subject confirmed with Enter (guide + messages), topic required, pipeline errors surfaced instead of hanging, model servers started in sequence (concurrent start-up failed on the DGX Spark) | done (v0.2.5) |
| 2.6 | Subject indexes record their embedding model and are re-embedded automatically when it changes (mock index used with a real model failed: 256 vs 384 dimensions) | done (v0.2.6) |
| 2.7 | Material panel scrolls and follows the text while it is written; no output cap for generator and integrator; context length configurable (32k for large and medium in full) | done (v0.2.7) |
| 2.8 | Small model memory share raised (0.10 left Gemma 4 E4B FP8 without cache on the DGX Spark at cold start) | done (v0.2.8) |
| 2.9 | Updated inference configuration: mean pooling for multilingual-e5 (indexes re-embedded automatically) and the Gemma 4 reasoning parser | done (v0.2.9) |
| 2.10 | Compiled kernels kept in a volume; small-model cache fixed in bytes (first start of a new container failed on the DGX Spark: torch.compile peak) | done (v0.2.10) |
| 2.11 | Lite validated on an RTX 4080 SUPER (x86_64): eager mode (compilation ran out of memory at 16 GB), no reasoning parser in lite (streaming returned empty text), subject entered in a separate "New subject" field instead of Enter, required-field markers and hint under Create, empty-material safeguard, Gemma revisions pinned, manual installation guide and troubleshooting | done (v0.2.11) |
| 2.12 | Option 3 default uses the pre-quantized FP8 26B (converting the 16-bit checkpoint at start-up was killed for lack of memory on the DGX Spark); `.env.reference` with the NVFP4 reference configuration, so nothing is pasted by hand | done (v0.2.12) |
| 2.13 | A file whose text is already in the subject is reported as a copy instead of silently replacing the existing one (same PDF under another name); corrected the configuration check in the docs | done (v0.2.13) |
| 2.14 | Library table shows every document (the table component showed only the first rows when drawn in a hidden tab) | done (v0.2.14) |
| 3 | Option 3 FP8 path validated from scratch; manual routes M2 and M3 validated; prompt tuning for non-language subjects | next |
| 4 | Documentation, screenshots, demo video, versioned GitHub release and archival DOI | |
| 5 | SoftwareX manuscript (code metadata table, illustrative example, impact from the CALICO study) | |
