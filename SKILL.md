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
  - **`docs/FINDINGS.md`** (`≤250L`): load-bearing measurements and negative receipts (`Reopen if` on closed recipes); push raw tables to `docs/reference/`.

**Never keep in a repo:** `docs/RULINGS.md` (duplicates `CONSTRAINTS.md`) or per-repo `docs/RESOURCES.md` (shared servers, exclusions, paths, and quota policies belong in centralized external config such as `$XDG_CONFIG_HOME/resources/`, never duplicated in repo docs or client memory).

## Modes

- **init:** settle `G0`, archetype, and real hard limits (using `grill-intent` when available; ask only what code/specs leave open), then scaffold only the docs needed for that archetype ([doc set](references/doc-set.md)).
- **restructure:** run the 3-phase **Code + Config + Docs** cleanup—deduplicate code/config and remove monkeypatches/hardcoded paths first, kill phantom limits, rewrite lean docs, and verify with tests + cold read ([restructure](references/restructure.md)).
- **audit:** run `check_docs.py --git` and a fresh-agent **cold read** without rewriting files unless defects are found.

## Tools & Cold-Read Check

- `python3 scripts/check_docs.py [--git] <repo>` — checks broken links, `CLAUDE.md` shadowing, `G0` presence (when `GOAL.md` exists), `PLAN.md` `## Now`, un-evicted done rows, line-count budgets, duplicate `RULINGS.md` / `RESOURCES.md`, expired `Expires:` constraints, stale closed findings, and (with `--git`) unmerged/merged extra branches and stale worktrees.
- `scripts/transcripts.py` (`owner_records(path)`) — extracts owner-authored messages from Claude Code, Codex, Antigravity JSONL transcripts, and Hermes SQLite DBs.
- **Cold-read check:** give a fresh read-only agent *only* the repo's `AGENTS.md` (no conversation context) and ask it to state the goal, binding limits, current next step, and build/test command. Fix any misread or ambiguous sentence and re-check only that sentence.
