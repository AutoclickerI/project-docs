# project-docs

A skill for keeping a research or engineering repository's docs aligned with the owner's ultimate goal (`G0`), with no invented constraints and no historical clutter.

## Layout

- `SKILL.md` — principles, modes (`grill`, `init`, `restructure`, `ruling`, `review`), and cold-read check.
- `references/doc-set.md` — skeletons for root `AGENTS.md` and `docs/{GOAL,CONSTRAINTS,RULINGS,PLAN,SOTA,FINDINGS,RESOURCES}.md` (+ `docs/reference/` and `FOCUS.md`).
- `references/grill.md` — question-tool interview rules and question bank.
- `references/restructure.md` — 8-step workflow for cleaning up existing repos.
- `scripts/check_docs.py` — structural checker for links, `G0`, `PLAN Now`, and due/dangling rulings.
- `scripts/transcripts.py` — extracts owner-authored messages from Claude Code, Codex, and Antigravity JSONL transcripts.

## Usage

```bash
python3 scripts/check_docs.py /path/to/repo
python3 -m pytest -q tests/
```

MIT License — see [LICENSE](LICENSE).
