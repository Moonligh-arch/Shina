# Yumina.exe

> **A local AI companion, built to grow beyond a conventional chatbot.**

Yumina is a personal AI companion project designed to run locally on a computer. It combines conversational interaction, persistent memory, coding assistance, visual generation experiments, and an evolving training pipeline into one integrated system.

The project is developed with a simple philosophy:

**Yumina should not merely answer questions. She should be able to understand context, remember meaningful information, assist with practical tasks, and gradually improve through a controlled learning process.**

This project is a personal, ongoing experiment in building and understanding AI systems—not simply integrating an external AI API.

---

## Table of Contents

- [Overview](#overview)
- [Project Goals](#project-goals)
- [Architecture](#architecture)
- [Features](#features)
- [Memory System](#memory-system)
- [Coding and Visual Generation](#coding-and-visual-generation)
- [Training and Evaluation](#training-and-evaluation)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Running Yumina](#running-yumina)
- [Data and Storage](#data-and-storage)
- [Development Status](#development-status)
- [Design Principles](#design-principles)

---

## Overview

Yumina is designed as a local-first AI companion.

Unlike a conventional chatbot that treats every conversation as an isolated interaction, Yumina is being developed with a persistent memory system and a structured approach to retaining useful context.

The system currently has two primary interaction interfaces:

| Interface | Purpose |
|---|---|
| GUI (`app.py`) | Main conversational interface |
| CLI (`yumina_cli.py`) | Coding assistance, experimentation, and visual generation |

Both interfaces are part of the same broader project, although their responsibilities are currently separated.

The application uses a local inference runtime through Ollama, allowing the language model to run on the user's own machine.

## Project Goals

The long-term objectives of Yumina include:

1. **Local AI Companion** — Run an AI companion locally without depending on a remote conversational API for its primary inference.
2. **Persistent Memory** — Retain meaningful information across conversations through a structured memory system.
3. **Natural Interaction** — Develop a consistent personality and conversational behavior rather than producing generic assistant responses.
4. **Coding Assistance** — Generate, validate, execute, and improve code for practical tasks.
5. **Visual Generation** — Generate drawings and visual compositions programmatically using Pycairo.
6. **Continuous Improvement** — Build a controlled pipeline for collecting, evaluating, and preparing training data.
7. **Modularity** — Keep the system divided into components that can be developed and improved independently.

## Architecture

Yumina is organized around several cooperating components.

```text
                  ┌──────────────────────┐
                  │       Yumina         │
                  │    Local AI System   │
                  └──────────┬───────────┘
                             │
              ┌──────────────┴──────────────┐
              │                             │
       ┌──────▼──────┐               ┌──────▼──────┐
       │     GUI     │               │     CLI     │
       │  app.py     │               │yumina_cli.py│
       └──────┬──────┘               └──────┬──────┘
              │                             │
       ┌──────▼──────┐               ┌──────▼──────┐
       │ Memory Core │               │ Coding Core │
       └──────┬──────┘               └──────┬──────┘
              │                             │
              └──────────────┬──────────────┘
                             │
                    ┌────────▼────────┐
                    │  Ollama Runtime │
                    │ Local Inference │
                    └─────────────────┘

              ┌─────────────────────────────┐
              │       Training Core        │
              │ Dataset / Evaluation /     │
              │ Backend / Model Management │
              └─────────────────────────────┘
```

The diagram represents the project's conceptual organization. Not every component is fully integrated into both interfaces yet.

## Features

### 1. Conversational Interface

The GUI is the primary interface for interacting with Yumina.

Implemented capabilities include:

- Conversational interaction with a local language model.
- Chat history and conversation archive.
- Sidebar-based interface.
- Automatic memory extraction.
- SQLite-backed persistent storage.

The GUI is built using PySide6.

### 2. Local Inference

Yumina uses Ollama as its local model runtime.

The development environment has used a 4B-class model for local inference, with the goal of keeping the system usable on consumer hardware.

The inference layer is intended to remain modular so that the underlying model can be changed without redesigning the entire application.

### 3. Persistent Memory

Yumina has a dedicated memory subsystem designed to distinguish meaningful user context from ordinary conversation history.

Its components include:

- `memory.py`
- `memory_extractor.py`
- `memory_evaluator.py`
- `memory_reevaluator.py`

More details are provided in the [Memory System](#memory-system) section.

### 4. Coding Assistant

The CLI provides a dedicated coding assistant.

Its capabilities include:

- Code generation.
- Streaming responses.
- Syntax and AST validation.
- Safety checks.
- Code execution.
- Self-correction experiments.
- Pycairo scene planning and generation.

### 5. Visual Generation

Yumina experiments with programmatic visual generation through Pycairo.

The objective is general-purpose drawing generation, including objects, icons, landscapes, compositions, and other visual designs.

The system uses a scene-planning approach to break down a visual request into components before generating the drawing code.

SVG output is also used in the development and evaluation workflow.

---

## Memory System

One of Yumina's central components is its structured memory architecture.

The system distinguishes three different kinds of information:

### Raw Conversation

Raw conversation represents the actual interaction history.

It is not automatically considered valuable training data.

The intended retention policy is temporary: raw conversation is retained for approximately seven days before deletion.

### Persistent Memory

Memory contains useful contextual information extracted from conversations.

Examples include:

- User preferences.
- Habits and recurring behavior.
- Relevant personal context.
- Communication preferences.
- Information that may improve future interactions.

The memory architecture uses three temporal layers:

| Layer | Purpose |
|---|---|
| Short-term | Recently relevant information |
| Mid-term | Context that remains useful over a longer period |
| Long-term | Information with lasting relevance |

Memory entries can have expiration rules and are subject to reevaluation.

### Expired Training Data

When information expires, it may enter a separate evaluation and training-data preparation process.

This creates a distinction between:

- Information retained for future conversations.
- Information retained temporarily as conversational history.
- Information considered useful for future model improvement.

The objective is to prevent ordinary conversations from being indiscriminately treated as training material.

---

## Coding and Visual Generation

The coding engine is implemented in:

`core/coding_engine.py`

Its development includes several components:

| Component | Responsibility |
|---|---|
| `OllamaClient` | Communicates with the local inference runtime |
| `CodeValidator` | Validates generated code |
| `CodeRunner` | Handles code execution |
| `CodingAssistant` | Coordinates coding assistance |
| Scene Planner | Plans visual compositions |
| Scene Generator | Generates drawing code |
| Self-Correction | Experiments with correcting generated code |

The visual generation workflow follows a two-pass scene-planning approach.

Instead of directly producing an entire drawing in one step, the system first plans the composition and then generates the corresponding code.

The generated code is subjected to validation and execution checks.

**Current development focus:** improving visual quality, scene consistency, and the reliability of the self-correction process.

---

## Training and Evaluation

Yumina includes an experimental training infrastructure intended to support controlled model improvement.

The training subsystem contains:

- Dataset builders.
- Dataset validation.
- Dataset coordination.
- Training backend abstraction.
- Trainer.
- Artifact evaluation.
- Memory evaluation.
- Model management.
- DirectML training backend prototype.

### Training Pipeline

The development pipeline follows this general sequence:

```text
Conversation / Memory Data
          │
          ▼
    Dataset Builder
          │
          ▼
   Dataset Validator
          │
          ▼
       Trainer
          │
          ▼
   Training Backend
          │
          ▼
    Model Artifact
          │
          ▼
   Artifact Evaluator
          │
          ▼
   Candidate Model
          │
          ▼
     Model Manager
```

A prototype has demonstrated the flow from training through artifact evaluation and candidate model management.

However, this does not mean that the complete model fine-tuning workflow is already production-ready.

The training infrastructure is still being developed and evaluated.

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Primary programming language |
| Ollama | Local inference runtime |
| PySide6 | Desktop GUI |
| SQLite | Persistent local storage |
| Pycairo | Programmatic drawing generation |
| SVG | Visual output and rendering workflow |
| JSONL | Dataset storage |
| DirectML | Experimental training acceleration backend |
| Git | Version control |

### Development Environment

The project has been developed primarily on Windows.

The original goal is to make local AI experimentation possible on consumer hardware, including systems with limited memory and integrated graphics.

---

## Project Structure

```text
LocalAI/
│
├── app.py
├── yumina_cli.py
│
├── core/
│   ├── artifact_evaluator.py
│   ├── coding_engine.py
│   ├── directml_training_backend.py
│   ├── memory.py
│   ├── memory_dataset_builder.py
│   ├── memory_evaluator.py
│   ├── memory_extractor.py
│   ├── memory_reevaluator.py
│   ├── model_manager.py
│   ├── trainer.py
│   ├── training_backend.py
│   ├── training_dataset_builder.py
│   ├── training_dataset_coordinator.py
│   └── training_dataset_validator.py
│
├── data/
│   ├── local_ai.db
│   └── training/
│       ├── conversation_dataset.jsonl
│       ├── memory_dataset.jsonl
│       └── training_manifest.json
│
├── docs/
│   └── identity/
│       ├── YUMINA_ARCHITECTURE.md
│       ├── YUMINA_IDENTITY_SYSTEM.md
│       ├── YUMINA_MEMORY_SPEC.md
│       ├── YUMINA_ORIGIN.md
│       └── YUMINA_TRAINING_SPEC.md
│
└── generated/
```

The structure above reflects the project's known source files and directories. Additional local development files may exist.

---

## Running Yumina

### Prerequisites

- Windows development environment.
- Python.
- Ollama installed and running.
- A compatible local language model.
- Project dependencies installed in the Python environment.

### GUI

Run the main application:

```powershell
python app.py
```

### CLI

Run the coding assistant:

```powershell
python yumina_cli.py
```

The CLI is primarily intended for coding assistance, visual generation experiments, and development workflows.

> Dependency installation instructions may be added once the project's dependency manifest and environment setup are finalized.

---

## Data and Storage

Yumina stores its persistent application data locally.

| File | Description |
|---|---|
| `data/local_ai.db` | SQLite application database |
| `conversation_dataset.jsonl` | Conversation training dataset |
| `memory_dataset.jsonl` | Memory training dataset |
| `training_manifest.json` | Dataset and training metadata |

The database and datasets are important parts of the project because they contain persistent application state and collected development data.

They are therefore included in the project's backup repository.

Temporary environments, Python cache files, and local secrets are excluded from version control.

---

## Development Status

The project is actively evolving. The following table distinguishes implemented components from experimental and planned work.

| Component | Status |
|---|---|
| Local inference through Ollama | Implemented |
| GUI chatbot | Implemented |
| CLI coding assistant | Implemented |
| SQLite persistence | Implemented |
| Memory extraction | Implemented |
| Short/mid/long-term memory layers | Implemented |
| Memory expiration and reevaluation | Implemented |
| Conversation archive and dataset preparation | Implemented |
| Dataset validation | Implemented |
| Training backend abstraction | Implemented |
| Training artifact evaluation prototype | Experimental |
| Model candidate management | Experimental |
| DirectML training backend | Prototype |
| Pycairo code generation | Implemented |
| Code validation and execution workflow | Implemented |
| Two-pass scene planning | Implemented |
| Visual quality and self-correction improvements | In progress |
| Full model fine-tuning workflow | Not yet finalized |
| Complete integration of all components | In progress |

---

## Design Principles

Yumina is developed around several principles:

**1. Local First**

Primary inference and persistent application data should remain on the user's machine.

**2. Memory Should Be Selective**

Not every conversation deserves to become a permanent memory or training example.

**3. Separate Responsibilities**

Conversation, memory, coding, visual generation, and training should remain modular.

**4. Controlled Improvement**

New model artifacts should be evaluated before being considered candidates for use.

**5. Practical Development**

Features should be tested through actual execution rather than relying solely on theoretical architecture.

**6. Personality Matters**

Yumina is intended to develop consistent conversational behavior, natural interaction, and a recognizable identity—not merely produce technically correct answers.

---

## Project Philosophy

Yumina.exe is more than an experiment in running a language model locally.

It is an attempt to understand how an AI companion can be built from the ground up: from inference and memory to coding, visual generation, and controlled learning.

The project is still evolving. Some components are already functional, some remain experimental, and others are long-term goals.

The purpose is not to pretend that everything has already been solved.

**The purpose is to keep building, understanding, testing, and improving.**

---

*Yumina.exe — A little AI project, with a lot of ambition.*
