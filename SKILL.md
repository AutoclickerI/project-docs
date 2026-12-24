---
name: project-docs
description: "Use when initializing, auditing, or restructuring a repository's code hygiene, config boundaries, and docs."
metadata:
  short-description: Keep repositories lean, general, and aligned with the goal
---

# Project docs

A fresh agent knows only what the repository's code and docs say. Keep each fact once in its owning file, drop stale history (`git` keeps history), separate general code from user/environment config, and match doc weight to the repository's archetype.

## Repo archetypes ([templates](references/doc-set.md))

Choose the lightest archetype that fits the repo—never scaffold empty ceremony:

- **Standard (tool / library / app / service):**
  - **`AGENTS.md`** (`≤30L`): repo-local boot entry point only (1-line purpose, layout, build/test commands, links to repo docs). Never paste global working-style, git-workflow, or host/quota boilerplate here.
  - **`docs/PLAN.md`** (`≤120L`): crash-safe live state (`## Now` first): active tasks, worktrees, next checks; rewrite in place and evict completed rows immediately.
  - **`docs/CONSTRAINTS.md`** (`≤120L`, optional): include only when real external or owner hard limits exist. **Never edit without explicit owner instruction.**
  - **`docs/reference/environment.md`** (optional): repo-local build setup, caches, and data paths.
- **Research / optimization / contest** (adds to Standard):
  - **`docs/GOAL.md`**: single objective (`G0`), scoring/target, and ranked subgoals. **Never edit without explicit owner instruction.**
  - **`docs/SOTA.md`** (`≤60L`): current verified best vs physical/grader ceiling and largest remaining gap.
  - **`docs/FINDINGS.md`** (`≤250L`): load-bearing measurements and negative receipts (`Reopen if` on closed recipes). Raw logs, sweep dumps, and bulk tables are **data artifacts** (keep in `results/`, external storage, or git commits and cite `commit:path` + `sha256`—never dump raw logs/tables into `docs/reference/`).
  - **`docs/reference/`** (bounded): current, topic-named operational/design docs needed to act (`≤12` files, `≤300L/file`, `≤2,000L` total, every file reachable from `AGENTS.md` or a top-level doc, zero `archive-*` / `*_logs.md` / `*_dump.md` files).

**Never keep in a repo:** `docs/RULINGS.md` (duplicates `CONSTRAINTS.md`), per-repo `docs/RESOURCES.md` (shared servers, exclusions, paths, and quota policies belong in centralized external config such as `$XDG_CONFIG_HOME/resources/`, never duplicated in repo docs or client memory), or archive/log Markdown dumps (`git` keeps history).

## Modes

- **init:** settle `G0`, archetype, and real hard limits (using `grill-intent` when available; ask only what code/specs leave open), then scaffold only the docs needed for that archetype ([doc set](references/doc-set.md)).
- **restructure:** run the 3-phase **Code + Config + Docs** cleanup—deduplicate code/config and remove monkeypatches/hardcoded paths first, kill phantom limits, rewrite lean docs, and verify with tests + cold read ([restructure](references/restructure.md)).
- **audit:** run `python3 scripts/check_docs.py <repo> --git` and a fresh-agent **cold read** without rewriting files unless defects are found.

## Tools & Cold-Read Check

- `python3 scripts/check_docs.py <repo> [--git] [--ratchet[=BASE]]` — checks broken links, absolute/home/tmp link targets, `CLAUDE.md` shadowing, `AGENTS.md` (`≤30L`), required `docs/PLAN.md` (`## Now`), un-evicted done rows, `docs/reference/` budgets (`≤12` files, `≤300L/file`, `≤2,000L` total), forbidden archive/log dump filenames, unreachable orphan reference docs, duplicate `RULINGS.md` / `RESOURCES.md`, expired `Expires:` constraints, stale closed findings, and (with `--git`) stale branches/worktrees. Use `--ratchet` to check growth against `HEAD` or `--ratchet=BASE` for another revision.
- `scripts/transcripts.py` (`owner_records(path)`) — extracts owner-authored messages from Claude Code, Codex, Antigravity JSONL transcripts, and Hermes SQLite DBs.
- **Cold-read check:** give a fresh read-only agent *only* the repo's `AGENTS.md` (no conversation context) and ask it to state the goal, binding limits, current next step, and build/test command. Fix any misread or ambiguous sentence and re-check only that sentence.
