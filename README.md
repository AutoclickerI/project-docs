# project-docs

A general skill for initializing, auditing, and restructuring repositories so code stays deduplicated, config stays centralized, and docs stay lean and aligned with the goal.

## Layout

- `SKILL.md` — repo archetypes (*Standard* vs *Research*), modes (`init`, `restructure`, `audit`), tools, and cold-read check.
- `references/doc-set.md` — minimal skeletons for root `AGENTS.md` and `docs/{PLAN,CONSTRAINTS,GOAL,SOTA,FINDINGS}.md` (+ `docs/reference/` and `FOCUS.md`).
- `references/restructure.md` — 3-phase workflow covering code/config hygiene, boundary alignment, lean doc rewrites, and verification.
- `scripts/check_docs.py` — structural checker for links, `AGENTS.md` budgets, `CLAUDE.md` shadowing, `G0`, `PLAN Now`, duplicate `RULINGS.md`/`RESOURCES.md`, stale findings, and git branch/worktree hygiene.
- `scripts/transcripts.py` — extracts owner-authored messages from Claude Code, Codex, Antigravity transcripts, and Hermes SQLite databases.

## Usage

```bash
python3 scripts/check_docs.py path/to/repo --git
python3 scripts/check_docs.py path/to/repo --git --ratchet
python3 scripts/check_docs.py path/to/repo --git --ratchet=HEAD~1
python3 -m pytest -q tests/
```

Use `--ratchet` to compare the working tree with `HEAD`, or `--ratchet=BASE` to choose another Git revision. The checker compares file count, total lines, and each file's line count independently. It fails if a count grows and exceeds its budget, or if there are reference files to compare and Git cannot read the baseline.

MIT License — see [LICENSE](LICENSE).
