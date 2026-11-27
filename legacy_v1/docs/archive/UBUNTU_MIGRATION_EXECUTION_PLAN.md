# Yumina — Ubuntu Migration Execution Plan
**Date:** 2026-11-14  
**Repository:** `Moonligh-arch/Shina`  
**Default branch:** `master`  
**Status:** Prepared; local Ubuntu execution is pending.

This document is the operational companion to `PROJECT_HANDOVER_2026-11-14.md`. It records what was inspected, what is missing, and the intended end-to-end migration sequence.

---

## 1. Repository inspection results

Confirmed accessible on `master`:
- `README.md`
- `.gitignore`
- `app.py`
- `yumina_cli.py`
- `core/coding_engine.py`
- `core/memory.py`
- `core/memory_extractor.py`
- `core/memory_evaluator.py`
- `core/memory_reevaluator.py`
- `core/artifact_evaluator.py`
- `core/model_manager.py`
- `core/trainer.py`
- `core/training_backend.py`
- `core/directml_training_backend.py`
- `core/memory_dataset_builder.py`
- `core/training_dataset_builder.py`
- `core/training_dataset_coordinator.py`
- `core/training_dataset_validator.py`
- `docs/identity/YUMINA_ARCHITECTURE.md`
- `docs/identity/YUMINA_IDENTITY_SYSTEM.md`
- `docs/identity/YUMINA_MEMORY_SPEC.md`
- `docs/identity/YUMINA_ORIGIN.md`
- `docs/identity/YUMINA_TRAINING_SPEC.md`
- `data/training/conversation_dataset.jsonl`
- `data/training/memory_dataset.jsonl`
- `data/training/training_manifest.json`
- `docs/archive/PROJECT_HANDOVER_2026-11-14.md`

Repository metadata confirms private visibility, default branch `master`, and push/admin permissions for the connected account.

Not found at repository root:
- `requirements.txt`
- `pyproject.toml`

The SQLite file `data/local_ai.db` is present in the repository, but the GitHub text-file reader cannot decode it as UTF-8 because it is a binary SQLite database. Its existence is confirmed by the README's tracked data layout and the binary decode response; its integrity has **not** yet been checked.

The training manifest still contains Windows absolute paths under `C:\Users\Sonata\LocalAI\...`. Those paths are stale on Ubuntu and must be regenerated or updated by the existing dataset coordinator after validating its behavior. Do not blindly edit the manifest before reviewing the builder/coordinator logic.

The conversation and memory JSONL files contain personal conversation/memory records. Keep the repository private, do not paste their contents into public issues, and do not publish derived datasets without a separate privacy review.

## 2. Dependency analysis

Observed direct imports in the currently inspected runtime:
- GUI `app.py`: PySide6.
- CLI/coding engine: Python standard library and internal `core` modules; generated drawing workflow uses Cairo/Pycairo.
- Cairo system development headers are needed to build Pycairo on Ubuntu if a compatible wheel is not used.
- `core/artifact_evaluator.py`: imports PyTorch.
- `core/directml_training_backend.py`: imports both PyTorch and `torch_directml`. This is Windows/DirectML-specific and must not be installed or imported as part of the normal Ubuntu runtime.
- Ollama calls are made directly over Python's standard-library `urllib`; the Ollama Python package is not currently required by the inspected code.

No dependency manifest currently exists. Therefore, do not run a broad `pip install` based on guesses. The initial Ubuntu runtime environment should install only the verified GUI/drawing packages. Training/evaluation extras should be isolated and documented later.

## 3. Files added for migration

- `scripts/bootstrap_ubuntu.sh`: safe initial Ubuntu bootstrap. Installs OS prerequisites, creates/reuses `.venv`, installs PySide6 and Pycairo, and checks imports. It does not install Ollama, pull models, alter source files, or delete existing data.
- `docs/archive/PROJECT_HANDOVER_2026-11-14.md`: historical project and benchmark checkpoint.

The bootstrap script has been committed but **has not been executed on the user's computer**.

## 4. Execution sequence on Ubuntu

### A. Preserve the Windows copy first
Before switching or deleting anything:
- Leave `C:\Users\Sonata\LocalAI` intact.
- Ensure any uncommitted Windows changes are committed or separately backed up.
- Do not copy the Windows `.venv` or `.venv-directml` into Ubuntu.
- Keep a separate backup of the SQLite database and training data if there is any uncertainty about what is tracked.

### B. Verify Ubuntu host
Open a terminal and run:

```bash
lsb_release -a
uname -a
python3 --version
free -h
df -h "$HOME"
lspci -nnk | grep -EA3 'VGA|3D|Display'
```

Confirm the installed Ubuntu release, Python version, available RAM/disk, and AMD graphics driver. Do not assume the distro release or ROCm/Vulkan support without checking the actual host.

### C. Clone the repository without overwriting existing folders

```bash
mkdir -p "$HOME/Projects"
cd "$HOME/Projects"
git clone https://github.com/Moonligh-arch/Shina.git
cd Shina
git status --short --branch
git log -5 --oneline --decorate
```

If `Shina` already exists, do not clone over it. Inspect it first and choose a new directory or fetch safely.

Confirm the latest checkpoint and migration-plan files exist:

```bash
git ls-files docs/archive docs/identity data
git status --short
```

### D. Run the project bootstrap

```bash
chmod +x scripts/bootstrap_ubuntu.sh
./scripts/bootstrap_ubuntu.sh
```

The script uses `sudo apt-get` and installs build/runtime prerequisites. Review it before execution if you want to inspect every command. It does not remove project files or databases.

### E. Install Ollama on Linux

Use the official Linux installation instructions:
`https://ollama.com/download/linux`

The official installer command is:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Then verify:

```bash
ollama --version
systemctl status ollama --no-pager
curl -fsS http://127.0.0.1:11434/api/version
```

Do not expose port 11434 to the LAN. Yumina currently expects a local API endpoint.

### F. AMD Radeon 660M acceleration verification

Do not assume the Radeon 660M is supported by the ROCm backend just because it is an AMD GPU. First record:
- `lspci -nnk`
- `glxinfo -B` (install `mesa-utils` if needed)
- `vulkaninfo --summary` (install `vulkan-tools` if needed)
- Ollama service logs and `ollama ps` during inference.

Recent Ollama versions have Vulkan support enabled by default for broader AMD/Intel coverage, while the older ROCm support list did not include every integrated GPU. Test the installed Ollama build and actual hardware before selecting a backend. CPU inference is an acceptable fallback for the initial migration verification.

Official references:
- Ollama Linux installation: `https://ollama.com/download/linux`
- Ollama GPU documentation: `https://docs.ollama.com/gpu`
- Ollama Vulkan/GGUF update: `https://registry.ollama.com/blog/improved-performance-and-model-support-with-gguf`

### G. Restore the model

Check first:

```bash
ollama list
```

If `qwen3.5:4b` is absent:

```bash
ollama pull qwen3.5:4b
```

Then verify:

```bash
ollama show qwen3.5:4b
```

Model storage may be configured separately if disk placement requires it. Do not move or delete the Windows model store until the Ubuntu model is verified.

### H. Verify application imports and entry points

```bash
.venv/bin/python - <<'PY'
import PySide6
import cairo
print("PySide6:", PySide6.__version__)
print("Pycairo:", cairo.version)
PY
```

Then check:
```bash
.venv/bin/python -m compileall -q app.py yumina_cli.py core
```

This is a syntax/import compilation check, not proof that every runtime path works. Run GUI and CLI smoke tests only after confirming Ollama is running and the model is available.

### I. Validate data before use
- Make a separate copy of `data/local_ai.db` before any app startup that may write to it.
- Use Python's `sqlite3` module to run `PRAGMA integrity_check;` on a copy.
- Validate each JSONL line parses as JSON without printing its personal contents.
- Review the training manifest and regenerate its Windows absolute paths through a verified project workflow.
- Do not run dataset builders that overwrite existing files until their output paths and overwrite behavior are inspected.

### J. Record Ubuntu baseline
Record:
- Ubuntu release/kernel.
- Python and pip versions.
- Ollama version.
- Model tag and quantization.
- GPU backend actually used (Vulkan/ROCm/CPU).
- `ollama ps` context and processor placement.
- Idle/loaded RAM.
- Text and vision timing with fixed prompts and output limits.

Compare with the Windows baseline in the handover document, but label results by OS and runtime. Do not claim equivalence based on one run.

## 5. Known compatibility work — do not silently patch during migration

- `app.py` and `core/coding_engine.py` contain Windows-specific console encoding setup guarded by `sys.platform == "win32"`; this is already conditional and should not break Ubuntu.
- `core/directml_training_backend.py` depends on `torch_directml`; keep it out of the Ubuntu default runtime. Design a separate backend strategy only when the training phase is resumed.
- `training_manifest.json` contains Windows paths and needs a portable-path solution.
- The GUI and CLI currently call Ollama separately; this is a known architectural issue to address in Phase 1a, not a reason to rewrite them during OS setup.
- Code execution in the coding engine is not a complete security sandbox. Do not expose it to untrusted code or network execution during migration tests.
- No formal dependency manifest exists yet. After runtime verification, add a reviewed manifest with pinned versions and separate optional development/training extras.

## 6. Completion criteria

Migration is complete only when all are true:
1. Ubuntu host and graphics stack are identified.
2. Repository is cloned and Git history/branch verified.
3. All tracked docs, source files, SQLite data, and datasets are present.
4. Database integrity check passes on a backup copy.
5. JSONL datasets parse successfully.
6. Python runtime dependencies import successfully.
7. Ollama service responds locally.
8. `qwen3.5:4b` is available and completes a smoke inference.
9. GPU backend is identified or CPU fallback is explicitly recorded.
10. GUI and CLI smoke tests are completed or their blockers documented.
11. Windows original remains preserved until Ubuntu verification is complete.

After these criteria, resume Phase 1a Iteration 2 (Yumina daemon/API) from the handover checkpoint.

---

**Operational rule:** no destructive cleanup, no bulk dependency guessing, no silent source rewrites. Preserve, migrate, verify, then develop.
