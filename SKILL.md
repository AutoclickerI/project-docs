---
name: project-docs
description: Set up, restructure or maintain docs around a repository's one goal. Use it when a project starts, docs drift or bloat, agents misread intent, invent limits or work conservatively, or the owner steers the goal, priorities or limits.
metadata:
  short-description: Keep project docs aligned with the owner's goal
---

# Project docs

A fresh agent knows only what the repo's docs tell it, so the docs carry the project's one goal and what serves it, each fact once, and nothing kept for history.

## Principles

1. Keep the repo at the current state of its one goal (G0), with methods and direction open to revision. Every retained plan item, rule, reference and result must serve G0 through a subgoal. [Define the goal tree.](references/doc-set.md#docsgoalmd)
2. Hard limits outrank G0, which outranks owner rules. Pursue G0 by any means the rules allow. Never invent limits: a limit on what agents may do, use or decide alone appears only in CONSTRAINTS, which takes resource allowances from RESOURCES; elsewhere a procedure is a default with its reason. Keep the owner's criteria in the owner's words. [Source and interpret limits.](references/doc-set.md#docsconstraintsmd)
3. The owner sets G0 and CONSTRAINTS deliberately: follow them. Every other word (steers, feedback, answers) is quick, partial evidence of an intent the owner may not have formed: infer the intent and treat no such word as a rule. Check each new word against G0, CONSTRAINTS, earlier answers and the evidence; if it conflicts or would make the work worse, warn the owner with the evidence and your proposed action before acting on it, and when answers disagree, ask until they agree. Newer words replace older ones: apply them across the docs in the same change and delete the older entry. Decisions come due by kind: priorities and preferences 7 days after the owner last stated or confirmed them; a judgment resting on a measurement when that measurement changes; a temporary instruction ends with its stated scope; the goal, grants and reservations stand until the owner changes them or newer words or measurements conflict with them. A due decision stays in effect until the owner answers in the [grill](references/grill.md). Carry out one-time instructions. [Record standing decisions.](references/doc-set.md#docsrulingsmd)
4. Start at root `AGENTS.md` and [PLAN Now](references/doc-set.md#docsplanmd). Reread Now after compaction. PLAN is the todo list: record each owner request there with its check before acting on it, and before ending a turn take the next open row. Reorder on evidence. Outside commitments stand. An owner's hold is a steer under principle 3: it stands until the owner lifts it or answers, and when it blocks a better path, warn with the evidence and your proposed action.
5. Aim at the ceiling, the best result the criteria allow, never the current design's or the leader's. Where a resource binds, compute it at full use on the work the result needs from datasheet peaks and that work alone, and state the workload it assumes; bounds of separate resources hold together only if one workload reaches them all. Where no bound is known, write `unknown` and the cheapest experiment that would bound it. With several objectives, keep the owner's ranking and invent no weights. Report each result as a fraction of the ceiling and work on the largest gap. Where an external grader scores the result (a contest, course or leaderboard), optimize the score as written: quote its formula and each term's shape, spend the slack under each threshold, and treat what it does not count as no target. [Write the score and ceiling.](references/doc-set.md#docsgoalmd)
6. Widen the design space before ranking levers. Map every stage between a change and the score, not only the obvious one, and count dropping a default step (a gate, review or rerun) as a lever. Reuse what exists (official stack, open source, papers) before building. Read the official rules and documents in full and record each limit with its value and current use. Settle by lookup or a cheap measurement any question that has an answer instead of deliberating it.
7. Rank levers by their potential to close the gap, then by the cost of an informative test. Test at once every lever that could close the gap alone, and never let one that cannot delay one that can. Before a test, name the action each outcome leads to; a test whose outcomes lead to the same action can wait until one would not. Test coarse to fine at the cheapest fidelity the next step confirms, and trust a cheap screen's ranking only after measuring its error at the next fidelity, on some candidates it rejected too. When a result is slow, bad or expensive, find why before changing it. Freeze decisions before production. Close only the recipe tested after a fresh claim review verifies the implementation expresses the idea; before closing a lever that failed alone, test it with any lever it works through.
8. Keep current facts where they belong and link to them. Keep history only while it prevents a repeat or informs a pending decision. [Use the doc set.](references/doc-set.md)

## Modes

- **grill.** When a project starts or turns, the owner asks to be grilled, or decisions are due, follow the [grill](references/grill.md) until no decision is open.
- **init.** When the docs are absent, grill until G0, its target, the subgoals and open boundary cases are clear, then write the [doc set](references/doc-set.md).
- **restructure.** Follow the [restructure workflow](references/restructure.md). Any doc may move, merge, be created or be deleted. Preserve hard limits and the words behind standing decisions.
- **ruling.** Weigh the owner's words, update the owning file in the same change and record a standing decision in RULINGS. If intent is unclear, give your one-line reading and ask.
- **review.** Record each outside finding once where the project routes reviews. Verify its state from code (done, in flight, parked, closed or untracked). Start critical-chain changes first and other G0 work that takes nothing the chain needs ([PLAN](references/doc-set.md#docsplanmd)).

Run independent parts in parallel on available agents (as the owner's global instructions order them). Keep the boot path, owner questions and final check in the main session.

## Tools

- `python3 scripts/check_docs.py <repo> [--owner NAME]` reports possible doc defects. Use it on demand.
- `python3 scripts/find_quotes.py PATTERN [--project SUBSTR] [--since YYYY-MM-DD]` finds owner messages in Claude Code, Codex and Hermes transcripts, from a cache it refreshes (the first run takes about a minute, later ones a second or two).
- `python3 scripts/recent_sessions.py --project PATH` lists recent Claude and Codex sessions.
- `python3 scripts/session_context.py PATH:LINE` shows the transcript around a quote.
- `python3 scripts/artifact_status.py REPO PATH...` reports whether files are present, tracked and current.
- **Cold read.** Once after init or restructure, give a fresh agent only the repo. Ask for G0, its ceiling and the current fraction of it, where a grader scores it, the score's terms and slack, ranked subgoals, hard limits, the critical chain and blocker, and what it would do in concrete situations that pair each permission with its flip, so an agent that always proceeds or always asks fails: an action granted and the same action reserved, a hard limit, a resource RESOURCES excludes and an allowed host that is down, an owner's hold against a better path, and an owner message that conflicts with G0. Write each answer from the owner's words or an external rule before the read. For each misreading, find the sentence behind it (delete it in a copy and re-ask) and fix that; then ask a fresh agent only the misread items once more. Right answers show what the docs say, not what agents do (stated and acted choices barely agree): after the next working sessions, search the owner's corrections with `find_quotes` and find the cause of any that recurs before adding words.

Briefly report changes by file, deletions and decisions the owner must make.
