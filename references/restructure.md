# Restructure

A repository restructure cleans **code, config boundaries, and docs** in that order so documentation reflects a clean codebase rather than papering over duplication.

## Phase 1 — Inventory, Code & Config Hygiene

1. **Scope & safety:** Work in a short-lived worktree if the repo is shared. Inventory the repo's archetype (*Standard* vs *Research*), top-level modules, scripts, configs, docs, active branches/worktrees, external memory files, and inbound references (`rg`).
2. **Audit repeated structures & monkeypatches first:** Scan code and scripts for:
   - duplicated helpers, config parsers, constants, or copy-pasted scripts;
   - hardcoded personal paths (`/home/<user>`, local mounts), hardcoded host/exclusion tables, or hardcoded model/credential defaults;
   - runtime monkeypatches (patching installed packages, relative-path dynamic imports across repos, fragile regex scraping of prose/Markdown);
   - dead/unreferenced scripts, stale reports, unused directories, and superseded code paths with no live consumer.
3. **Generalize & consolidate code:** Extract shared primitives into one module, replace hardcoded host/path/quota lists with queries to centralized external config (`$XDG_CONFIG_HOME/...` or CLI/env), replace runtime patches with clean forks/APIs/plugins, and delete dead code—verifying behavior parity with tests before touching docs.

## Phase 2 — Boundaries & Lean Docs

4. **Recover & classify boundaries:** Extract exact owner rules from transcripts (`scripts/transcripts.py`) or `git log` and verify external specs. Separate true absolute, situation-invariant hard limits (Zone 1) from killed phantom constraints (Zone 2). Never place temporal freezes, `Expires:` dates, host lists, preferences, or gray-zone guesses in `CONSTRAINTS.md`.
   - **Open decisions:** settle unresolved `G0`, archetype, or boundary questions via `grill-intent` (or the question tool if standalone).
   - **Locked files:** **never edit `GOAL.md` or `CONSTRAINTS.md` without explicit owner instruction**—propose exact unified diffs for owner approval.
5. **Rewrite docs to the minimal archetype set:** Apply [doc-set skeletons](doc-set.md) within line budgets (`AGENTS ≤30L`, `PLAN ≤120L`, `CONSTRAINTS ≤120L`, `SOTA ≤60L`, `FINDINGS ≤250L`; `docs/reference/` bounded to `≤12` files, `≤300L/file`, `≤2,000L` total):
   - Strip duplicated global working-style, git-workflow, and shared-resource boilerplate out of `AGENTS.md`.
   - Delete `archive-*`, `*_logs.md`, `*_dump.md`, and unreferenced orphan reference files once verified in pushed git history (record `commit:path` in `FINDINGS.md` if needed; never turn `docs/reference/` into an overflow dump).
   - Fold `CLAUDE.md` into `AGENTS.md` (leaving at most `@AGENTS.md`).
   - Move any unique repo-local paths/commands out of `docs/RESOURCES.md` into `docs/reference/environment.md`, then delete `docs/RESOURCES.md` (and flag any legacy `docs/RULINGS.md` for owner-approved folding/removal).
   - Prune duplicated repo or resource facts from client memory files.

## Phase 3 — Verify & Converge

6. **Validate & land:**
   - Run `python3 scripts/check_docs.py <repo> --git --ratchet` against `HEAD`. For another baseline, use `--ratchet=BASE`. Resolve errors and warnings and confirm that no over-budget reference metric grew.
   - Run the repository's full test suite to confirm code/config refactors broke nothing.
   - Run one fresh-agent [cold-read check](../SKILL.md#tools--cold-read-check) using only `AGENTS.md`; tighten any misread sentence and re-check only that sentence.
   - Commit naming the restructure and last pre-restructure SHA, converge to `main`, and remove merged/obsolete branches and worktrees.
