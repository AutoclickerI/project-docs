# The doc set

Match doc weight to the repo's archetype:
- **Standard (tool / library / app / service):** root `AGENTS.md` + `docs/PLAN.md` (+ `docs/CONSTRAINTS.md` only if real hard limits exist, + optional `docs/reference/environment.md`).
- **Research / optimization / contest:** adds `docs/GOAL.md`, `docs/SOTA.md`, `docs/FINDINGS.md`, and optional `docs/reference/` / per-lane `FOCUS.md`.

Write defaults with reasons, preserve original-language owner quotes, use absolute dates, and label estimates. Shared compute hosts, exclusions, workspace paths, and quota policies belong in centralized external config (e.g., `$XDG_CONFIG_HOME/resources/`)—never duplicate them in per-repo `docs/RESOURCES.md` or client memory.

### `AGENTS.md` (sole repo boot file, `≤30L`)
Keep `AGENTS.md` strictly **repo-local**. Do not copy global working-style, git-hygiene, or shared-resource instructions into every repository.
```markdown
# AGENTS
<One-line repo purpose (and G0 if research).> Owner: <Owner>.
Start at [PLAN Now](docs/PLAN.md#now). <Link only the docs this repo actually uses, e.g. GOAL / CONSTRAINTS / SOTA / FINDINGS / reference/environment.>

## Layout
- `<src/>` — <primary modules>
- `<tests/>` — <verification suite>

## Commands
- Fast check (`T0`): `<instant lint / typecheck / targeted unit test>`
- Suite (`T1`/`T2`): `<full test command or benchmark screen>`
- Release / final (`T3`, optional): `<end-to-end cert / build / ledger path>`
```

### `docs/PLAN.md` (`≤120L`, crash-safe live state)
Reread at session start, resume, and after compaction so work interrupted at any instant resumes cleanly. Put `## Now` first with active order, critical blocker, in-flight worktrees/jobs, and measured edit→verify loop time. Rewrite cells in place (no append-only diaries), separate start dependencies (`Depends on`) from merge gates, and **evict completed/settled rows immediately** (moving durable receipts to `FINDINGS.md` / `SOTA.md` first when present).
```markdown
# Plan
## Now
Updated <YYYY-MM-DD>.
- **Order:** 1. <...>; 2. <...>.
- **Loop:** <edit → test time; largest bottleneck>.
- **In flight / Parked:** <worktree/SHA + resume condition>.

## Ranked work
| Rank | Id | Depends on | Work | Done when | State |
## Open questions
- <Unresolved intent or boundary question awaiting owner confirmation.>
```

### `docs/CONSTRAINTS.md` (`≤120L`, optional — verified hard limits only)
**Never edit `CONSTRAINTS.md` without explicit owner instruction** (propose exact diffs for owner approval). Include only absolute, situation-invariant hard limits (Zone 1) and explicitly verified allowed space (`Phantom constraints killed`). Never put temporal freezes, `Expires:` dates, schedules, host lists, preferences, or gray-zone guesses here—put temporal state in `PLAN.md`, repo-local setup in `docs/reference/environment.md`, shared hosts/quotas in centralized external config, and empirical limits in `FINDINGS.md`. Never maintain a separate `docs/RULINGS.md`.
```markdown
# Constraints
Only absolute, situation-invariant binding limits. Everything outside Zone 1 is open design space.
## Hard limits (Zone 1)
1. **<Name>.** [hard] <Rule.> [external: <source>]
## Owner rules
2. **<Name>.** [owner] <Rule.> [<Owner>, <YYYY-MM-DD>]
## Phantom constraints killed (Zone 2 — explicitly allowed space)
- **<Assumed limit>:** NOT binding — <primary evidence and unlocked design axis>. [verified <YYYY-MM-DD>]
## Decision rights
- Reserved for owner: <list, or "none beyond global">.
```

### `docs/GOAL.md` *(research / optimization / contest repos)*
**Never edit `GOAL.md` without explicit owner instruction** (propose exact diffs for owner approval).
```markdown
# Goal
## G0 — <one-line ultimate objective>
## Score *(graded projects only: formula + Term | Shape | Limit | Now | Slack)*
## Target
Ceiling <value> (<binding spec/physics>). Now <current> = <share> ([SOTA](SOTA.md)); largest gap: <component>.
## Subgoals (ranked)
| Rank | Id | Subgoal | Serves G0 by | Done when |
## Non-goals
- <Deliberately excluded work.>
```

### `docs/SOTA.md` (`≤60L`, *research / optimization / contest repos*)
Standalone snapshot: reading it alone shows ceiling %, current best, largest gap, active hardware/ETA, and blockers.
```markdown
# SOTA
## Snapshot
| Ceiling (bound) | Current best (% of bound) | Largest gap | Active / ETA | Waiting on owner |
## Baseline & Current best
<Matched end-to-end results, dates, conditions, and receipts. Label projections separately.>
## Prior work & baselines
| Work | Conditions / Relevance | Transfer (`ADOPT` / `ADAPT` / `CLEAN-ROOM` / `BUILD` + bottleneck) | Evidence |
```

### `docs/FINDINGS.md` (`≤250L`, *research / optimization / contest repos*)
Load-bearing measurements and receipts. Raw logs, sweep dumps, and bulk tables belong in data storage or git commits (cited by `commit:path` + `sha256`), never as unbounded Markdown dumps in `docs/reference/`. Scope every negative conclusion via `Reopen if` so changed gates, hardware, or models auto-reopen killed ideas instead of burying them permanently.
```markdown
# Findings
| Quantity | Value ± uncertainty | Scope | Class (measured/static/model/official) | Receipt |
## Closed recipes
| Implementation tested | Result and cause | Rules out | Reopen if | Receipt |
## Failures
| Symptom | Cause | Avoid / fix | Receipt |
```

### Optional `docs/reference/` (`≤12` files, `≤300L/file`, `≤2,000L` total) & `FOCUS.md`
Keep only current, topic-named docs someone needs in order to act (every file reachable from `AGENTS.md` or a top-level doc; never create `archive-*`, `*_logs.md`, `*_dump.md`, or `*_legacy.md` files—commit and push history in `git` instead):
- `docs/reference/environment.md`: repo-local setup, build/test commands, caches/seeds, and data paths (never duplicate shared host tables or quota policies here).
- `docs/reference/style.md`: writing template, language/register, fixed terms, and review rules.
- `FOCUS.md` (per parallel lane): `State`, `Next step`, `Its check`, `Blocker`.
