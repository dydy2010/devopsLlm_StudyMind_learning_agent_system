# Integration Step Log - Round 1 (Non-Destructive)

Date: 2026-05-06

## Goal
Implement the first integration round cautiously, without deleting files, while preparing for later merge reconciliation with BDL-11 by clearly differentiating duplicate logic files.

## What Was Changed

### 1. Created src-based staging duplicates with `_adrin` suffix
These were added as temporary compatibility snapshots while preserving all originals:

- `src/studymind/frontend/app_adrin.py` (from `app.py`)
- `src/studymind/agents/orchestrator_adrin.py` (from `orchestrator.py`)
- `src/studymind/core/state_adrin.py` (from `state.py`)
- `src/studymind/core/config_adrin.py` (from `config.py`)
- `src/studymind/agents/analyzer_adrin.py` (from `agents/analyzer.py`)
- `src/studymind/agents/generator_adrin.py` (from `agents/generator.py`)
- `src/studymind/agents/scheduler_adrin.py` (from `agents/scheduler.py`)
- `src/studymind/rag/chroma_adrin.py` (from `utils/chroma.py`)
- `src/studymind/rag/chunking_adrin.py` (from `utils/chunking.py`)
- `src/studymind/rag/embeddings_adrin.py` (from `utils/embeddings.py`)

### 2. Added package init files
To keep package paths explicit and import-safe in the src structure:

- `src/studymind/__init__.py`
- `src/studymind/agents/__init__.py`
- `src/studymind/core/__init__.py`
- `src/studymind/frontend/__init__.py`
- `src/studymind/rag/__init__.py`

### 3. Duplicate registry (merged into this file)

Canonical runtime target remains `src/studymind/*` in future merge rounds.

#### Mapping

- `app.py` -> `src/studymind/frontend/app_adrin.py`
- `orchestrator.py` -> `src/studymind/agents/orchestrator_adrin.py`
- `state.py` -> `src/studymind/core/state_adrin.py`
- `config.py` -> `src/studymind/core/config_adrin.py`
- `agents/analyzer.py` -> `src/studymind/agents/analyzer_adrin.py`
- `agents/generator.py` -> `src/studymind/agents/generator_adrin.py`
- `agents/scheduler.py` -> `src/studymind/agents/scheduler_adrin.py`
- `utils/chroma.py` -> `src/studymind/rag/chroma_adrin.py`
- `utils/chunking.py` -> `src/studymind/rag/chunking_adrin.py`
- `utils/embeddings.py` -> `src/studymind/rag/embeddings_adrin.py`

#### Rules for next round

1. Keep imports and runtime execution on canonical modules only once canonical files are selected.
2. Treat `_adrin` files as temporary compatibility snapshots.
3. Do not add new business logic to both original and `_adrin` duplicates.
4. Remove `_adrin` files in a dedicated cleanup PR after integration stabilizes.

### 4. Updated ignore rules
Updated `.gitignore` to include local environment/cache paths:

- `.conda/`
- `.pytest_cache/`

## What Was Not Changed

1. No original runtime files were deleted in this round.
2. No original root files were renamed in place.
3. No business logic refactor was performed yet (this round is staging/differentiation only).

### 5. Added canonical src wrappers that preserve current runtime behavior
These canonical module paths were added so imports can start moving toward
src/studymind without rewriting teammate logic yet. Each wrapper delegates to
the existing root runtime as the source of truth for now.

- `src/studymind/frontend/app.py` -> delegates to `app.py`
- `src/studymind/agents/orchestrator.py` -> delegates to `orchestrator.py`
- `src/studymind/core/state.py` -> delegates to `state.py`
- `src/studymind/core/config.py` -> delegates to `config.py`
- `src/studymind/agents/analyzer.py` -> delegates to `agents/analyzer.py`
- `src/studymind/agents/generator.py` -> delegates to `agents/generator.py`
- `src/studymind/agents/scheduler.py` -> delegates to `agents/scheduler.py`
- `src/studymind/rag/chroma.py` -> delegates to `utils/chroma.py`
- `src/studymind/rag/chunking.py` -> delegates to `utils/chunking.py`
- `src/studymind/rag/embeddings.py` -> delegates to `utils/embeddings.py`

Why this step was chosen:

1. It makes the canonical package paths real and importable.
2. It keeps the working root runtime unchanged.
3. It avoids importing `_adrin` snapshots as live runtime modules.
4. It gives the next merge round one stable place to target for imports.

### 6. Added import-safety fixes for migration

Two low-risk compatibility fixes were added to reduce import-time breakage while
keeping behavior unchanged:

- `agents/analyzer.py` now imports `duckduckgo_search` and `firecrawl` lazily
	inside the functions that actually use them.
- `src/studymind/frontend/app.py` now imports the root Streamlit app lazily so
	canonical package discovery does not require Streamlit until execution time.

Why this was necessary:

1. Test collection and package import checks should not fail just because a
	 crawl-only dependency is unavailable before analyzer execution.
2. Structural migration should improve import safety, not make package loading
	 more fragile.

### 7. Migrated low-risk canonical foundation modules to real src content

The following canonical src modules now contain real Adrin-based content rather
than delegating back to root wrappers:

- `src/studymind/core/config.py`
- `src/studymind/core/state.py`
- `src/studymind/rag/chroma.py`
- `src/studymind/rag/chunking.py`
- `src/studymind/rag/embeddings.py`

What this means:

1. The canonical src package now has real foundational modules for config,
	shared state, and low-level RAG helpers.
2. Root originals were kept unchanged to preserve current runtime behavior.
3. This is a low-risk migration because these modules are small, shared, and
	structurally important for future package-local imports.

Why this step was chosen before agent migration:

1. It reduces future package coupling to root paths.
2. It keeps author logic intact while establishing stable canonical internals.
3. It avoids prematurely moving higher-risk orchestrator/agent behavior.

### 8. Migrated canonical analyzer to real src content

The canonical analyzer path now contains a real implementation:

- `src/studymind/agents/analyzer.py`

What was preserved:

1. Root `agents/analyzer.py` was left untouched.
2. `src/studymind/agents/analyzer_adrin.py` was kept as the preserved snapshot.
3. Behavior was ported from the working Adrin analyzer logic with only path-level
	changes toward canonical src modules.

What changed technically:

1. Imports now point to canonical `studymind.core` and `studymind.rag` modules.
2. Optional crawl/search dependencies remain lazily imported inside functions.
3. The analyzer can now evolve independently under the canonical src path while
	the original root implementation remains available for back-checking.

Why analyzer was chosen next:

1. It is lower risk than orchestrator because it is more self-contained.
2. It already depends mostly on the foundation modules migrated in the previous step.
3. It is a good test of whether the canonical src package can start hosting real
	runtime logic without changing user-facing flow yet.

### 9. Tightened migration rule: copy first, change only when necessary

After reviewing the first analyzer migration, the migration policy was tightened:

1. Future canonical src files should start as close as possible to the original
	Adrin source file.
2. Only make the minimum necessary changes for package paths, lazy imports,
	config consolidation, or validated project improvements.
3. Keep `_adrin` snapshots for back-checking in every step.
4. Avoid unnecessary drift in comments, variable names, structure, or syntax.

### 10. Migrated canonical generator to real src content

The canonical generator path now contains a real implementation:

- `src/studymind/agents/generator.py`

What was preserved:

1. Root `agents/generator.py` was left untouched.
2. `src/studymind/agents/generator_adrin.py` was kept as the preserved snapshot.
3. The canonical file was copied from the working Adrin generator logic as
	closely as possible, with only import path changes toward canonical src modules.

What changed technically:

1. Imports now point to canonical `studymind.core` and `studymind.rag` modules.
2. Generator behavior and prompt structure were kept aligned with the original source.
3. The canonical src package now hosts another real runtime module instead of a wrapper.

Why generator was chosen next:

1. It is self-contained and depends on already migrated core/rag foundations.
2. It is lower risk than scheduler and orchestrator.
3. It follows the tightened rule of copy-first, minimal necessary changes.

### 11. Migrated canonical scheduler to real src content

The canonical scheduler path now contains a real implementation:

- `src/studymind/agents/scheduler.py`

What was preserved:

1. Root `agents/scheduler.py` was left untouched.
2. `src/studymind/agents/scheduler_adrin.py` was kept as the preserved snapshot.
3. The canonical file was copied from the working Adrin scheduler logic as
	closely as possible, with only import path changes toward canonical src modules.

What changed technically:

1. Imports now point to canonical `studymind.core` and `studymind.rag` modules.
2. Scheduler behavior, prompt structure, and formatting logic were kept aligned with the original source.
3. The canonical src package now hosts the real scheduler runtime instead of a wrapper.

Why scheduler was chosen next:

1. It depends mainly on already migrated core/rag foundations.
2. It is still lower risk than orchestrator and frontend app migration.
3. It continues the copy-first, minimum-change migration pattern.

### 12. Migrated canonical orchestrator and frontend app to real src content

The last wrapper-based runtime paths now contain real implementations:

- `src/studymind/agents/orchestrator.py`
- `src/studymind/frontend/app.py`

What was preserved:

1. Root `orchestrator.py` and `app.py` were left untouched.
2. `src/studymind/agents/orchestrator_adrin.py` and `src/studymind/frontend/app_adrin.py`
	were kept as preserved snapshots.
3. Both canonical files were copied from the working Adrin sources as closely as
	possible, with only import path changes toward canonical src modules.

What changed technically:

1. Orchestrator imports now point to canonical `studymind.agents` and `studymind.core` modules.
2. Frontend app imports now point to canonical orchestrator/core modules instead of root modules.
3. The canonical src package now contains real end-to-end runtime paths for agents, core, rag, and frontend.

Why these two were migrated together:

1. The frontend app depends directly on orchestrator, so migrating them together keeps canonical paths aligned.
2. They were the last remaining wrapper-based runtime paths.
3. This completes the first full pass from wrapper staging to real canonical src runtime content.

## Why This Approach

1. Preserves teammate intent and recoverability.
2. Avoids risky destructive changes during early integration.
3. Creates clear naming boundaries for duplicate functionality before canonicalization.
4. Supports a later controlled cleanup PR after behavior is validated.

## Important Working Tree Note

An unrelated existing deletion was observed in git status:

- `new_plan_4weeks.md` (pre-existing; not modified by this round)

## Next Step (Planned)

1. Freeze new and updated imports to canonical src/studymind wrappers where safe.
2. Keep `_adrin` files as temporary compatibility artifacts only.
3. Continue replacing wrappers module-by-module only when the canonical implementation is verified.
4. Add focused validation after each migrated module group.
5. Keep `_adrin` snapshots in place for back-checking during later BDL-11 fusion.

## Validation Status After Wrapper Step

### What passed

1. New canonical wrapper files and updated compatibility files have no editor/Pylance errors.
2. The working root runtime was not deleted or renamed.
3. Canonical package paths now exist for frontend, agents, core, and rag concerns.

### What is currently blocked

1. Full package import smoke checks are currently blocked by local environment drift:
	- `chromadb` is missing from the active `.conda` environment.
	- `pytest` is missing from the active `.conda` environment.
2. This is an environment sync issue, not a structural path issue in the wrapper files.

### Interpretation

1. The repository migration step is in place.
2. Before the next validation round, the local `.conda` environment should be refreshed to match `environment.yml`.
3. After environment sync, rerun:
	- canonical package import smoke check with `PYTHONPATH=src`
	- full pytest validation
