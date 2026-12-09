# The doc set

Every repo has root `AGENTS.md` and `docs/{GOAL,CONSTRAINTS,RULINGS,PLAN,SOTA,FINDINGS,RESOURCES}.md`, plus optional `docs/reference/` and per-lane `FOCUS.md`. Write procedures as defaults with reasons, grants as `you may <action>`, preserve original-language quotes, use absolute dates, and label estimates.

### `AGENTS.md` (sole boot file)
```markdown
# AGENTS
<Repo summary and G0 in owner's words.> Owner: <Owner>.
Start at [PLAN Now](docs/PLAN.md#now). Only [CONSTRAINTS](docs/CONSTRAINTS.md) binds; everything else is a default to improve when G0 gains, and you decide alone everything it does not reserve. Read [RESOURCES](docs/RESOURCES.md), [GOAL](docs/GOAL.md), [PLAN](docs/PLAN.md), [FINDINGS](docs/FINDINGS.md), [SOTA](docs/SOTA.md), [RULINGS](docs/RULINGS.md), and `docs/reference/...` on demand.

## Practice
- Follow PLAN Now as if the deadline is tonight (no pacing), cut its loop bottleneck first, reuse caches/OSS, measure instead of deliberating, and split independent tasks/hypotheses into parallel subagents/worktrees in priority order.
- Re-check global + repo RESOURCES.md and live host/quota status at session start, after compaction, and before dispatch: detour immediately on transient failures (never wait), never mark temporary outages/limits permanent, and reclaim recovered hosts or reset quotas right away.
- Update PLAN continuously as crash-safe resume state (record todos, running jobs/worktrees/paths, and next checks before/as you act; re-prioritize on new evidence; evict completed/stale/obsolete rows and columns, moving receipts to FINDINGS/SOTA); ask <Owner> about unresolved CONSTRAINTS boundary cases and due RULINGS.
- <Project-specific one-liners.>

## Commands
- Build: `<cmd>` | Screen: `<small fast check>` | Final: `<frozen-logic run>` | Ledger: `<path>`
```
Wrap runs in one append-only JSONL ledger (time, commit, config key, replicate, tier `screen|confirm|final`, cost, metric, verdict, artifact); refuse duplicate `(key, replicate, tier)` unless overridden with reason.

### `docs/GOAL.md`
```markdown
# Goal
## G0 — <one-line ultimate goal> (<R-id>)
## Score *(graded projects only: formula + Term | Shape | Limit | Now | Slack table)*
## Target
Ceiling <value> (<binding resource/spec>). Now <current> = <share> ([SOTA](SOTA.md)); largest gap: <component>.
## Subgoals (ranked)
| Rank | Id | Subgoal | Serves G0 by | Done when |
## Non-goals
- <Deliberately excluded work.>
## Terms
- **<Term>:** <meaning for previously misread terms.>
```

### `docs/CONSTRAINTS.md`
Number hard limits before confirmed owner rules; quote external sources. Concrete checks derived from owner criteria go in `PLAN.md`, not here.
```markdown
# Constraints
Only binding limits (with [RESOURCES](RESOURCES.md)).
## Hard limits (bind above G0)
1. **<Name>.** [hard] <Rule.> [external: <source>]
## <Owner>'s rules (below G0)
2. **<Name>.** [owner] <Rule.> [<Owner>, R-<id>]
## Decision rights
- Reserved for <Owner>: <list w/ R-id, or "none beyond global">.
- You may: <grants beyond global, or "none">.
## Boundary cases
| Rule | Case | Reading | Status (allowed/forbidden R-id | asked date) |
```

### `docs/RULINGS.md`
Record verbatim sourced words behind G0, ranking, confirmed rules, and settled questions (`R-YYYYMMDD-n`). `Kind:` is `goal|grant|reservation` (stands), `priority|preference` (due 7d after latest date), `judgment` (due when measurement changes), or `temporary` (delete when scope ends). Delete stale/superseded entries.
```markdown
# Rulings
## R-YYYYMMDD-1 — <slug>
> <Exact quote.>
- Source: <transcript:line | commit>; <context>
- Kind: <kind> | Effect: <change> | Confirmed: <YYYY-MM-DD; answer>
## Dropped agent rules
| Rule | Dropped | Match |
```

### `docs/PLAN.md`
`PLAN.md` is the **crash-safe durable todo & resume state** (reread at startup, resume, and after compaction) so a session terminated at any instant resumes with zero lost progress. `Now` is always first and carries the live order, critical chain, in-flight jobs/worktrees/paths, and measured edit→verify loop time. Record active todos and in-flight state *before/as* you act (never only in conversation memory or ephemeral checklists); treat deadlines as tonight (never spread work across self-set future dates); launch independent or nearly-independent ready rows and hypotheses in parallel in priority order via isolated subagents/worktrees; **re-prioritize** whenever evidence or blockers shift; rewrite cells in place (no append-only diaries); and **immediately evict** completed, stale, superseded, or obsolete rows, sections, and columns (move durable receipts to `FINDINGS.md` and headline metrics to `SOTA.md` first). End a turn only when every open row is active/running or genuinely blocked.
```markdown
# Plan
## Now
Updated <date>.
- **Order** (<R-id>): 1. <...>; 2. <...>.
- **Chain:** <step> → <result>, blocked by <measured cause>.
- **Loop:** <step time> → … = <total>; largest cut by <lever>.
- **In flight / Parked:** <lane/SHA + resume condition>.

## Levers
| Lever | Stage | Potential (basis) | Cost | Standing |
## Ranked work
| Rank | Id | Serves | Work | Done when | Who | State |
## Open questions
- <Unknown that could change the plan.>
```

### `docs/SOTA.md`
Standalone PI dashboard: reading it alone shows ceiling %, gap, active HW/ETA, and blockers.
```markdown
# SOTA
## PI Snapshot
| Ceiling (bound) | Current best (% of bound) | Largest gap | Active hardware / ETA | Waiting on <Owner> |
## Baseline & Current best
<Reference & best receipts, dates, conditions.>
## Comparisons / Prior work
| Method/Work | Conditions/Relevance | Result/Reused? | Evidence |
```

### `docs/FINDINGS.md`
Keep measured quantities, resource-use receipts, exact negative recipes (never mechanism-wide closures), and non-obvious failure causes.
```markdown
# Findings
| Quantity | Value ± uncertainty | Scope | Class (measured/static/model/official) | Receipt |
## Closed recipes
| Recipe tested | Result | Mechanism | Leaves open | Receipt |
## Failures
| Symptom | Cause | Avoid / fix | Cost | Receipt |
```

### `docs/RESOURCES.md`
Allowances and standing exclusions only (inherit global defaults; cite `R-id` or external source for overrides; never put live free-RAM/disk numbers, current quota states, or temporary outages/busy hosts here or in `PLAN.md`/`FINDINGS.md`). Treat host failures and quota caps as transient: detour immediately to another healthy host or account (never wait), never mark them permanently unusable, and re-check global + repo `RESOURCES.md` plus live host/quota tools at session start, after compaction, and before dispatch so recovered hosts, freed GPUs, and reset quotas/tickets are reclaimed right away.
```markdown
# Resources
Inherit global servers and models. No project overrides.
```

### Optional `docs/reference/` & `FOCUS.md`
- `docs/reference/environment.md`: fastest setup, caches/seeds, inventory, external consumer files.
- `docs/reference/style.md`: template, language/register, fixed terms, banned phrases, argument spine, 1-pass review rule.
- `FOCUS.md` (per parallel lane): `State`, `Next step`, `Its check`, `Resources`, `Blocker`.
