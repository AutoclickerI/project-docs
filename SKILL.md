---
name: project-docs
description: "Use when initializing, auditing, or fixing repo docs."
metadata:
  short-description: Keep project docs aligned with the owner's goal
---

# Project docs

A fresh agent knows only what the repo's docs say: carry the project's one goal (`G0`) and what serves it, each fact once, nothing kept for history.

## Principles

1. **Goal tree:** Keep the repo at `G0`'s current state, with methods open to revision. Every retained doc, plan row, and result must serve `G0`. ([`docs/GOAL.md`](references/doc-set.md#docsgoalmd))
2. **Only CONSTRAINTS binds:** Hard limits > `G0` > confirmed owner rules. Never invent limits: prohibitions and reservations live only in `CONSTRAINTS.md` (with allowances from `RESOURCES.md`); everything else is a default to beat. Keep owner criteria in the owner's words.
3. **Steers are evidence, not records:** Check a steer against `G0`, `CONSTRAINTS`, and measurements, warn with evidence if it conflicts, then change the owning doc or code. Newer words replace older ones; transcripts and git keep the history.
4. **Boot at `AGENTS.md` + `PLAN.md` Now:** `PLAN.md` is crash-safe state: record running jobs, worktrees and next checks before acting, rewrite rows in place, and delete done or stale rows.
5. **Aim at the ceiling:** Compute the physical/grader ceiling from datasheets or scoring formulas, report results as a fraction of it, and attack the largest gap (spend slack under grader thresholds; ignore ungraded targets).
6. **Choose the next experiment.** Map the pipeline and reuse existing work first. Rank by credible gain on G0 and test cost. Run independent experiments in parallel. When a prototype loses to a tuned incumbent, separate inherent costs from missing optimizations. Compare the gain needed to win, including integration costs, with the net savings from a specific fix or combination. Test the cheapest change that could reverse the ranking. Transfer applicable optimizations. A failed implementation rules out only what it tested. Record what would make a deferred idea worth revisiting.
7. **Choose what to ship.** Keep the verified winner while testing challengers in isolation. State what screens leave unverified. Freeze logic before final runs. Replace the incumbent on a matched end-to-end win beyond noise under the same constraints. Delete the superseded path in that change. Keep each fact in its [owning doc](references/doc-set.md) and retain history only to prevent repeats.

## Modes

- **grill:** Settle open intent/due decisions via the question tool ([grill](references/grill.md)).
- **init:** Grill until `G0`, target, subgoals, and boundaries are clear, then write the [doc set](references/doc-set.md).
- **restructure:** Audit, classify, grill open decisions, rewrite to skeletons, and cold-read ([restructure](references/restructure.md)).
- **review:** Verify outside findings against live code, start critical-chain fixes first, run independent work in parallel.

## Tools

- `python3 scripts/check_docs.py <repo>` — structural check (boot links, `G0`, `PLAN Now`, broken links, PLAN bloat).
- `scripts/transcripts.py` (`owner_records(path)`) — extract owner-authored messages from Claude Code, Codex, Antigravity JSONL transcripts, and Hermes SQLite session DBs.
- **Cold read:** After `init`/`restructure`, give a fresh agent only the repo and test paired concrete situations (grant vs reservation, hard limit, excluded vs down host, owner hold vs better path, conflicting prompt, fixable slowdown vs binding cost). Fix the exact sentence behind any misreading and re-test only misread items.
