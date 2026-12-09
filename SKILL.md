---
name: project-docs
description: Set up, restructure or maintain docs around a repository's one goal. Use when a project starts, docs drift or bloat, agents misread intent, invent limits or work conservatively, or the owner steers the goal, priorities or limits.
metadata:
  short-description: Keep project docs aligned with the owner's goal
---

# Project docs

A fresh agent knows only what the repo's docs say: carry the project's one goal (`G0`) and what serves it, each fact once, nothing kept for history.

## Principles

1. **Goal tree:** Keep the repo at `G0`'s current state, with methods open to revision. Every retained doc, plan row, and result must serve `G0`. ([`docs/GOAL.md`](references/doc-set.md#docsgoalmd))
2. **Only CONSTRAINTS binds:** Hard limits > `G0` > confirmed owner rules. Never invent limits: prohibitions and reservations live only in `CONSTRAINTS.md` (with allowances from `RESOURCES.md`); everything else is a default to beat. Keep owner criteria in the owner's words.
3. **Weigh steers & expire decisions:** Treat steers/feedback as partial evidence of intent — check against `G0`, `CONSTRAINTS`, and measurements, warn with evidence if conflicting, and let newer words replace older ones immediately. Standing decisions expire by kind: `priority`/`preference` after 7d, `judgment` when its measurement changes, `temporary` when its scope ends; `goal`/`grant`/`reservation` stand until changed.
4. **Boot at `AGENTS.md` + `PLAN.md` Now; keep `PLAN.md` crash-safe; re-check live resources; sprint in parallel:** Read `PLAN Now` at startup, resume, and after compaction, and re-check global + repo `RESOURCES.md` and live host/quota status at startup, after compaction, and before dispatching work. Treat `PLAN.md` as durable crash-safe state so a session terminated and resumed at any instant loses zero progress: record active todos, running jobs/worktrees/paths, and checks before/as you act (never only in conversation memory), continuously re-prioritize on new evidence or blockers, rewrite cells in place (no append-only diaries), and immediately evict completed, stale, superseded, or obsolete rows and columns (moving durable receipts to `FINDINGS.md` and headline metrics to `SOTA.md`). Treat outages, busy hosts, and exhausted quotas as transient: detour immediately to another healthy host or account (never wait on a broken resource), never record temporary unavailability as a permanent ban in repo docs, and reclaim resources as soon as they return (reboot, recovery, quota reset, or reset ticket). Treat every deadline as tonight (never pace across remaining calendar days); before ending a turn, split independent or nearly-independent ready rows and hypotheses into parallel isolated subagents/worktrees in priority order.
5. **Aim at the ceiling:** Compute the physical/grader ceiling from datasheets or scoring formulas, report results as a fraction of it, and attack the largest gap (spend slack under grader thresholds; ignore ungraded targets).
6. **Widen, reuse, then rank & fan out:** Map the full pipeline (incl. dropping default gates/reruns), reuse OSS/papers/official stacks first, measure instead of deliberating, and rank levers by gap-closure potential / test cost. Test independent top-ranked hypotheses in parallel (screen coarse-to-fine, never serially when separable), freeze logic before final runs, and close only verified recipes (not mechanisms).
7. **Single source, no archives:** Keep current facts in their owning doc and link to them; keep history only while it prevents a repeat or informs a pending decision. ([doc-set](references/doc-set.md))

## Modes

- **grill:** Settle open intent/due decisions via the question tool ([grill](references/grill.md)).
- **init:** Grill until `G0`, target, subgoals, and boundaries are clear, then write the [doc set](references/doc-set.md).
- **restructure:** Audit, classify, grill open decisions, rewrite to skeletons, and cold-read ([restructure](references/restructure.md)).
- **ruling:** Update the owning doc + `RULINGS.md` in one change; ask if unclear.
- **review:** Verify outside findings against live code, start critical-chain fixes first, run independent work in parallel.

## Tools

- `python3 scripts/check_docs.py <repo>` — structural check (boot links, `G0`, `PLAN Now`, broken links, dangling/due rulings).
- `scripts/transcripts.py` (`owner_records(path)`) — extract owner-authored messages from Claude Code, Codex, and Antigravity JSONL transcripts.
- **Cold read:** After `init`/`restructure`, give a fresh agent only the repo and test paired concrete situations (grant vs reservation, hard limit, excluded vs down host, owner hold vs better path, conflicting prompt). Fix the exact sentence behind any misreading and re-test only misread items.
