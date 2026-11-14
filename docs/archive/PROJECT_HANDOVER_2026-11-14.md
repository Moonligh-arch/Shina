# Yumina Project Handover & Preservation Checkpoint
**Checkpoint date:** 2026-11-14  
**Purpose:** Preserve the current Windows-era work and provide a reliable handover for the planned migration to Ubuntu.  
**Project repository:** `Moonligh-arch/Shina` (private; default branch: `master`)  
**Project identity:** Yumina.exe / LocalAI

---

## 1. Freeze status

The Windows benchmark/inventory workflow is **paused at the user's request**. Do not continue installing packages, running benchmark scripts, changing model settings, or modifying the Windows project until the migration plan resumes.

This checkpoint preserves the work and decisions available at the time of writing. It does not claim that the Ubuntu migration has already happened, nor that any local Windows files have been modified.

## 2. Current repository

The repository was located and its `README.md` inspected.

- Repository: `https://github.com/Moonligh-arch/Shina`
- Default branch: `master`
- Visibility: private
- README identifies the project as Yumina.exe.
- Existing project contains GUI, CLI, memory, coding/visual generation, and experimental training subsystems.
- README describes the current historical development environment as Windows and the inference runtime as Ollama.

The repository is the code handover/source of truth for the migration. Preserve its existing history and files. Do not overwrite or replace the project wholesale during migration.

## 3. Previous development environment (Windows)

Previously used local project path:
`C:\Users\Sonata\LocalAI`

Relevant environment details:
- Windows
- Python virtual environments: `.venv` and `.venv-directml` (historically used for app and DirectML/training experiments)
- Ollama version observed: `0.40.13`
- Ollama model storage: `E:\OllamaModels`
- Ollama API: `http://127.0.0.1:11434/api/chat`
- Model: `qwen3.5:4b`
- Model file: approximately 3.3 GB, Q4_K_M, 4.2B parameters
- Laptop: AMD Ryzen 5 6600H, Radeon 660M integrated graphics, 16 GB installed RAM (Windows reported about 13.75 GB visible RAM)

The Windows project directory and its data should remain intact until the repository has been cloned and verified on Ubuntu. Do not delete the old environment as part of the migration.

## 4. Iteration 1 benchmark findings — preserved, not a final certification

### Model metadata
Observed from `ollama show qwen3.5:4b`:
- Architecture: qwen35
- Parameters: 4.2B
- Quantization: Q4_K_M
- Metadata context length: 262144
- Capabilities reported: completion, vision, tools, thinking
- Vision projector: CLIP
- Actual model metadata supports vision, and API tests successfully processed images.

### Text generation
One observed run:
- `think=false`
- Requested context: 8192, while `ollama ps` showed 4096
- Output: 285 tokens
- Generation duration: about 26.24 seconds
- Approximate speed: 10.86 tokens/second

This was a single sample, not a stable benchmark.

### RAM observations
With model loaded:
- Free RAM observed around 1.76–1.99 GB
- `llama-server` working set around 4.19–4.37 GB
- `llama-server` private memory around 4.94–5.13 GB

With model stopped:
- Free RAM observed around 6.16 GB

The approximate difference in free RAM was about 4.17 GB in those snapshots. This is an observed change in system memory pressure, not an exact universal model memory requirement. Shared GPU memory overlaps system RAM and must not be added to RAM totals as if it were separate physical memory.

### GPU observation
One Task Manager snapshot:
- Radeon 660M utilization around 97%
- Dedicated GPU memory around 1.5/2.0 GB
- Shared GPU memory around 4.6/6.9 GB
- Total GPU memory around 6.1/8.8 GB
- Temperature around 50°C

Important: `ollama ps` showing 100% GPU describes model placement/offload, not live GPU utilization.

### Vision observations
- Qwen processed test images successfully.
- It generally recognized the number and broad arrangement of characters/objects.
- Color, eye state, small accessories, and fine details were inconsistent across tests.
- One different-image warm run: total about 29.67 seconds, prompt evaluation about 13.92 seconds, generation about 15.61 seconds, 200 output tokens, approximately 12.82 tokens/second.
- That response stopped at the 200-token output cap; this was a configured limit, not proof of a model crash.
- A repeated same-image test produced about 12.20 tokens/second generation speed. Prompt caching likely explains the much faster prompt evaluation on the second request.

### Benchmark conclusion
The model is operational for local text and image inference on the Windows laptop. Performance is usable for experimentation but memory headroom is tight. Vision detail accuracy needs a broader benchmark. Context-length behavior remains unresolved because requested `num_ctx=8192` did not match the observed `ollama ps` context of 4096.

Do not treat these measurements as final Ubuntu performance numbers. Re-run a controlled subset after Ubuntu setup, recording OS, driver/runtime, model, context, prompt, output cap, cold/warm state, RAM, GPU, and timing.

## 5. Architecture decisions to carry forward

The following decisions were made during the design and audit discussions and remain the intended direction unless explicitly revised:

1. **Centralized Yumina Core.** GUI and CLI become clients of the same Core rather than maintaining separate logic.
2. **Local daemon/API.** A local daemon exposes HTTP endpoints and SSE for health/status, sessions, messages, and event streaming.
3. **Modular monolith.** Keep clear module boundaries; do not split into microservices.
4. **One model communication path.** Model Router → Model Interface → Provider. Other components must not call Ollama directly.
5. **Primary model.** Qwen 3.5 4B is the current primary candidate. Add specialist models only if benchmarks demonstrate material value and acceptable resource/latency cost.
6. **Session isolation.** Use request/session IDs to prevent cross-session contamination.
7. **Fault tolerance.** Components should fail independently, degrade gracefully, use bounded retries, expose observable health, and report degraded status honestly.
8. **Priority and cancellation.** Active user requests preempt background work. Chat has highest priority. Background jobs yield; cancellation and recovery must be tested.
9. **Data separation.** Distinguish Experience (raw event), Memory (retained useful information), and Knowledge (classified information/conclusion with evidence and confidence).
10. **Hybrid memory.** SQLite structured memory plus optional lightweight semantic index and a separate experience archive. Retrieve only relevant memory, not the entire database.
11. **Privacy controls.** Support inspecting source, correcting, avoiding, deleting, and exporting memory. Sensitive information must not automatically become training data.
12. **Identity and evolution.** Core Identity is immutable by autonomous processes. Personality/reasoning may evolve only within identity boundaries. Long-term changes go through an Evolution Manager and approval gates where required.
13. **Learning levels.** L1 Memory, L2 Contextual, L3 Strategy are primary. L4 Model Training is optional/later.
14. **Reflection.** Task-local hypotheses may be formed from one experience; long-term behavioral changes require repeated evidence and controlled review.
15. **Visual intelligence.** Separate Visual Perception (understanding user images) from Visual Evaluation (evaluating Yumina-generated images). Use rules/pixel/image analysis first; model-based semantic evaluation only when justified.
16. **Security.** Treat user text, images, documents, tool outputs, and retrieved memories as untrusted data, not system instructions. Code execution must be isolated; AST validation alone is not a sandbox.
17. **Logs and local API.** Bind local API to loopback, require a local token, validate Host/Origin, restrict token file permissions, redact secrets, and define log retention.
18. **Resource policy.** The earlier approximately 5 GB total Yumina footprint is a target to validate, not a proven feasible limit. Measure model runtime separately from Core/UI/background overhead. Shared iGPU memory overlaps system RAM.
19. **Context policy.** Measure actual active context. Reserve output tokens, reduce history before sacrificing required output budget, especially for long Pycairo code.
20. **Training reality.** The existing DirectML prototype was not genuine Qwen fine-tuning; a toy `Linear(1,1)` model was trained on message/character counts. Do not describe it as actual LLM training. Real fine-tuning remains future work and may require offline/cloud hardware if justified.

## 6. Audit findings to retain

The earlier audit found issues that must not be forgotten when components are revisited:

- Coding engine: oversized mixed prompts; AST/regex checks are not a security sandbox; scene planner can lose context; JSON fence parsing issue; no reliable visual feedback loop; self-correction status can be misleading; path normalization/collision risks; weak blank-SVG checks.
- Memory: duplicate definitions; global DB path issue; foreign-key enforcement disabled in the observed implementation; memory retrieval injects too much; training-value handling bug; evaluator may delete without review.
- Memory extraction/evaluation: single-message context limitations; prompt-injection boundary weaknesses; silent error paths; uncalibrated model scores; privacy/consent risks; score-reset issue.
- Dataset builders/coordinator/validator: expired/status-agnostic data inclusion; raw session dumps; insufficient quality filtering/chunking/privacy exclusion; weak readiness checks and validation.
- Training: DirectML backend was a toy demonstration, not Qwen fine-tuning; trainer lifecycle and state transitions were incomplete; model manager metadata did not guarantee model activation.
- GUI: direct raw Ollama calls bypassed shared Core; HTML injection risk; in-flight session switching could contaminate conversations; no streaming; unbounded history.
- CLI: more advanced coding workflow existed separately from the GUI, demonstrating the need for a shared Core.

These are audit notes, not claims that the code has already been fixed.

## 7. Roadmap state at handover

Phase 0 — Audit/specification: completed as a design/review phase.

Phase 1a — Minimal Core:
- Iteration 1: hardware/model capability benchmark — partially completed on Windows; paused for OS migration.
- Iteration 2: daemon, local HTTP API, health, authentication, one Ollama request path.
- Iteration 3: sessions and shared conversation; GUI/CLI integration.
- Iteration 4: streaming/SSE, cancellation, simple queue, priority.

Phase 1b — Evaluation and reliability:
- Evaluation harness and 20–30 Pycairo test cases.
- Structured logs, database migrations, backup/restore, resource monitoring, reliability tests.

Later phases:
- Phase 2: Identity/Personality MVP.
- Phase 3: Memory/Experience/Knowledge.
- Phase 4: Technical Intelligence and isolated code execution (WSL2 was the previously preferred sandbox direction).
- Phase 5: Visual Intelligence.
- Phase 6: Reflection/Evolution MVP.
- Phase 7: advanced learning and optional offline training.
- Phase 8: integration and optimization.

Do not jump directly to advanced learning or model fine-tuning before the Core and evaluation foundations are stable.

## 8. Specification documents discussed

The following documents were drafted/discussed in the prior design work:
- `YUMINA_CORE_ARCHITECTURE_SPECIFICATION.md`
- `YUMINA_DATA_ARCHITECTURE.md`
- `YUMINA_RESOURCE_POLICY.md`
- `YUMINA_EVALUATION_SPECIFICATION.md`
- `YUMINA_SECURITY_SPECIFICATION.md`
- `YUMINA_DEVELOPMENT_ROADMAP.md`

Their existence in the conversation does **not** prove that they are present in this GitHub repository. Verify the repository tree before assuming they were committed. The repository README also references existing identity documents under `docs/identity/`; preserve those as well.

## 9. Migration principles: Windows → Ubuntu

The intended development environment is changing to Ubuntu. The exact Ubuntu release, target directory, GPU driver/runtime path, and model storage path must be verified on the target machine rather than guessed.

Migration must preserve:
- Git history and current branch state.
- All source files and existing documentation.
- SQLite database and any other valuable user/application data.
- Dataset JSONL files and training manifests.
- Generated artifacts that are meaningful evidence or required by the project.
- Model and benchmark metadata needed to reproduce results.
- Existing identity and project philosophy.

Migration must not blindly copy Windows virtual environments, caches, compiled artifacts, or OS-specific runtime binaries into Ubuntu. Recreate the Python environment from a reviewed dependency manifest after inspecting the repository. Keep the old Windows directory untouched until the Ubuntu clone is verified and important data has been accounted for.

The first Ubuntu setup should be an environment/repository migration and integrity check—not an implementation sprint. After that, resume the roadmap from the preserved checkpoint. Do not silently restart from Phase 0 or discard the Windows benchmark evidence.

## 10. Immediate next actions after this checkpoint

1. Inspect the full repository tree and current branch/commit before cloning.
2. Verify which architecture/specification documents and data files are already committed.
3. Prepare Ubuntu and clone `Moonligh-arch/Shina` into the chosen project directory.
4. Verify Git status, branch, commit, source files, docs, database/datasets, and generated artifacts.
5. Recreate the Python environment on Ubuntu using only dependencies actually required by the project.
6. Verify Ollama installation, model availability, and the appropriate AMD GPU/runtime path on Ubuntu.
7. Re-run controlled benchmark checks and compare them against the Windows baseline above.
8. Resume Phase 1a Iteration 2 only after the migration and baseline are verified.

---

**Handover rule:** Preserve first, inspect second, migrate third, verify fourth, continue development fifth. Never sacrifice existing project data or decisions for a cleaner setup.
