# The doc set

Every repo gets a root `AGENTS.md` and all seven owner docs under `docs/`. Use `README.md` to describe the project and how to build and run it. Keep domain references under `docs/reference/` and one `FOCUS.md` where each parallel lane works.

Keep each current, necessary fact once in its owning file and link elsewhere. State a limit on what agents may do or use only in CONSTRAINTS. Elsewhere write a procedure as a default with its reason (`Default: <how>; <what it prevents> (<receipt>)`), which an agent changes when G0 gains, and a power the owner grants as a grant (`you may <action>`). Use the shortest exact, natural sentences, preferring general rules to case lists and omitting restatements, derivations, incidental history, narration, hedging, boilerplate and facts agents can cheaply recover.

Leave live capacity and usage to measurement. When editing, delete obsolete or completed material that serves no future work. Use plain English, preserve quotes in their original language and use absolute dates (`2026-10-23 15:1x KST`). Cite a receipt for every number or label it a model or estimate.

## Skeletons

Replace `<...>`. Keep every heading, including empty sections. Include lines marked *(no global file)* only if agents lack shared owner instructions.

### AGENTS.md (repo root)

Use AGENTS.md as the sole boot file. Keep its practice and commands project-specific. Limit boot docs to what the next work needs, with rationale, inventories, dropped rules, open questions and global instructions kept at their sources.

```markdown
# AGENTS

<What this repo is and its G0 in the owner's terms.> Owner: <Owner>.

Start at [PLAN Now](docs/PLAN.md#now), the current order. Only [CONSTRAINTS](docs/CONSTRAINTS.md) binds: every other line in these docs, this file included, is a default to change when G0 gains, and you decide alone everything it does not reserve for <Owner>. Read [project resources](docs/RESOURCES.md) when choosing hosts or models.
Read [GOAL](docs/GOAL.md), the rest of [PLAN](docs/PLAN.md), [environment](docs/reference/environment.md), [FINDINGS](docs/FINDINGS.md), [SOTA](docs/SOTA.md), [RULINGS](docs/RULINGS.md) and <docs/reference/...> on demand.

## Practice

- Follow PLAN Now, fix its bottleneck first and reuse caches and lane outputs from the environment doc.
- *(no global file)* Record each request from <Owner> as a PLAN row with its check before acting on it; before ending a turn, start the next open row.
- Update PLAN Levers with each verdict and change priorities through Now.
- Read the CONSTRAINTS boundary cases and ask <Owner> about unresolved ones.
- Early in a session, after starting the work that does not depend on them, grill <Owner> about due RULINGS entries (project-docs grill).
- Use the smallest informative step and skip fallbacks and ritual checks.
- *(graded projects)* Optimize the score as GOAL quotes it and spend the slack under its thresholds.
- Before building, look for something to reuse; before deliberating, look the answer up or measure it.
- When a result is slow, bad or expensive, find why before changing it.
- <Project practice, one line each.>
- *(no global file)* Aim at GOAL's ceiling, report results as a fraction of it and work on the largest gap.
- *(no global file)* Hard limits outrank G0, which outranks <Owner>'s rules. When a message from <Owner> conflicts with G0, CONSTRAINTS or an earlier answer, or a hold of theirs blocks a better path, tell <Owner> first with your proposed action. Follow one-time instructions; a hold stands until <Owner> lifts it or answers.

## Commands

- Build: <command>.
- Screen: <the smallest run that answers a development question, per area; minutes>.
- Final: <the result run; once, on frozen logic, never as a gate on each change>.
- Ledger: <path>; `<launcher>` appends every run and refuses one already done (see below).
```

Every run goes through a launcher that appends one JSON line to an untracked ledger: time, commit, config key, replicate (seed or repeat index), tier (`screen`, `confirm` or `final`), cost, metric, verdict (`valid`, `invalid` or `crashed`) and artifact path. The launcher refuses a run whose key and replicate already have a valid result at that tier unless given a reason, which it records. Replicates of one key measure run noise: never count them as independent cases or configs. FINDINGS cites ledger lines; nobody reads the ledger whole. Wrap the project's existing launcher rather than adding a second one.

### docs/GOAL.md

Open with G0. Use the owner's terms and link to the words behind standing decisions in RULINGS.

```markdown
# Goal

## G0 — <ultimate goal in one line>
<What is optimized, for whom and how it is measured. Distinguish the goal from milestones.> (R-<id>)

## Score
*(Only where an external grader scores the result: a contest, course or leaderboard.)* <The score, quoted from its source.>

| Term | Shape | Limit | Now | Slack |
|---|---|---|---|---|
| <term> | linear \| threshold \| pass/fail | <value (source)> | <value (receipt)> | <headroom to spend> |

## Target
Ceiling <value>: <binding resource> at full use on <the work the score needs> (<datasheet or spec>). Now <current> = <share> of it ([SOTA](SOTA.md)); the largest gap is <component, share>. <Milestones from the owner, leader or venue, with R-<id> or source.> Label agent estimates.

## Subgoals (ranked)

| Rank | Id | Subgoal | Serves G0 by | Done when |
|---|---|---|---|---|
| 1 | G1 | <...> | <mechanism> | <observable result> |
| 2 | G2 | <...> | <...> | <...> |

## Non-goals
- <Deliberately excluded work.>

## Terms
- **<Term>** means <meaning>. Include only previously misread terms.
```

### docs/CONSTRAINTS.md

Number hard limits before owner rules in ascending order. Give the old→new map in the renumbering commit. Quote the source of each hard limit. Hard limits come from outside or protect others, shared resources, safety or the owner's authority. Any rule from the owner requires their confirmation as a rule. Give system-enforced rules one line naming the enforcement.

Quote each owner criterion in the owner's words; a concrete check an agent derives from it (a count, suite or threshold) goes in PLAN as the current check and changes freely. Take the widest defensible reading of the source and ask the owner about open cases without imposing a bar. If an owner rule blocks a performance gain, take the gain, report it and propose dropping the rule.

```markdown
# Constraints

The project's only limits, with the allowances [RESOURCES](RESOURCES.md) sets. A limit written elsewhere binds only while it follows from one of these or a measured or external fact with no detour.

## Hard limits (bind above G0)

1. **<Short name>.** [hard] <Requirement or prohibition.> [external: <source>]

## <Owner>'s rules (below G0)

2. **<Short name>.** [owner] <Rule.> [<Owner>, R-<id>]

## Decision rights
- Reserved for <Owner>: <decisions only <Owner> makes, each with R-<id>, or "none beyond the global list">. Decide everything else alone.
- You may: <grants beyond the global list, worded as grants, or "none">. *(no global file: list them all.)*

## Boundary cases (what the rules allow)

| Rule | Case | Reading | Status |
|---|---|---|---|
| <n> | <Proposed action> | <What the source allows or forbids> | allowed (R-<id>) \| forbidden (R-<id>) \| asked <date> |
```

### docs/RULINGS.md

Record verbatim, sourced words behind current decisions about G0, ranking, confirmed rules and answers that G0 and good practice do not already settle, oldest first. Use `R-<YYYYMMDD>-<n>` and tag the owner's words `[<Owner>]`. Each owner-sourced rule cites only entries with `Confirmed:`, which records only the owner's yes to the entry's Effect: its date and an answer that names the effect (the option chosen or their sentence), since a bare yes or no takes its sense from the question and a date alone records nothing. A no deletes or rewrites the entry; an unclear answer is asked again. Give each entry a `Kind:`: `priority` and `preference` come due 7 days after their last date (the ID or `Confirmed:`); a `judgment` names the measurement it rests on and comes due when that changes; a `temporary` entry names its scope and is deleted when the scope ends; a `goal`, `grant` or `reservation` stands until the owner changes it or newer words or measurements conflict with it. A due entry stays in effect until the owner answers in the [grill](grill.md). Include fields only when they add information. Rewrite changed effects to their current state. Delete stale, superseded and falsely attributed entries, and mention false attributions in the commit. Ask about unrecoverable attributions.

In `Match`, give a regex for a dropped rule's typical wording. The checker scans owner docs and consumers for matches, skipping lines with a ruling ID, `superseded`, `not a rule` or `dropped agent rules`. Keep the table off the boot path.

```markdown
# Rulings

## R-20261023-1 — 2026-10-23 15:1x KST — <slug>
> <Exact words in the original language and spelling.>

- Source: <transcript path:line (including the current session) | commit>; <question or situation in one line>
- Kind: goal | priority | preference | judgment (rests on <measurement>) | temporary (until <scope>) | grant | reservation
- Effect: <rule n added or removed | G-ranking changed | answer's effect>
- Confirmed: <YYYY-MM-DD of the latest yes>; <the answer naming the effect, quoted with its source, or "in the words" if the quote above sets it>
- Intention: <if unclear from the words> (confirmed | inferred)
- Conflict: <conflict with R-<id> / rule <n> / G<k> and which prevailed>

## Dropped agent rules (do not reintroduce)

| Rule an agent introduced | Dropped | Match |
|---|---|---|
```

### docs/PLAN.md

Now is the current order: the first section and sole source for the order, chain and work in flight. It binds nothing; change it on evidence and say why. Apply owner changes to priority, scope or stops in the same turn. List in-flight lanes whose result can change the next chain decision and park others with their SHA. Start independent work immediately, prioritize the bottleneck and run off-chain work that serves G0 if it takes nothing the chain needs. Let deadlines order work. Skip self-imposed dates, phases, batches and waits. Now also keeps the loop from a change to its verified result, each step with its measured time (build, compile or synthesis, deploy, run, scoring, required gates and reviews, queues); the largest step's cut is chain work with an owner, not side work.

Name each row's lever in Work. Use the project's own coarse-to-fine stages. Park production runs behind any named decision that could invalidate them. States are `active` and `next` (optionally with `: <detail>`), or `parked: <named blocker>`. Resume when the blocker clears and quote owner holds until lifted. Ranked work is the todo list, which outlives the session's context. Record each owner request as a row with its check in the turn it arrives, before acting on it, unless it is a question or done within a few steps; rerank, and queue work the current item does not need behind it unless it outranks it. A check is the current default: change it in the row on evidence, never skip it silently. Before ending a turn, start the next open row; end only when every open row waits on the owner, a running job or another row. Delete finished rows and route results to SOTA or FINDINGS. Update PLAN when decisions or states change. Put measurements, including loop times, in FINDINGS when the lane ends.

```markdown
# Plan

## Now
Current order. Updated <date time>. Read after every compaction.
- **Order** (<Owner>, R-<id>): 1. <...>; 2. <...>.
- **Chain** (score <n of m>): <step> → <step> → <result>, blocked at <step> by <measured cause>. Give verdicts needed, measured time per verdict and earliest finish with all startable work in parallel.
- **Loop** (per verified change): <step> <time> → <step> <time> → … = <total>; largest <step> (<share>), cut by <lever> (<who>).
- **In flight**: <lane> can change <next chain decision>.
- **Parked**: <item> (<SHA>) resumes when <condition>.

## Levers
| Lever | Stage | Potential (basis) | Cost of an informative test | Standing |
|---|---|---|---|---|
| <family> | <stage> | <bound and basis \| pilot curve \| unknown> | <time and resource> | deciding \| decided: <choice> \| waits: <lever> \| under review: <claim> |

## Ranked work
| Rank | Id | Serves | Work | Done when | Who | State |
|---|---|---|---|---|---|---|
| 1 | P1 | G1 | <...> | <observable result and the check that shows it> | <...> | active |
| 2 | P2 | G2 | <...> | <...> | <...> | parked: implementation suspect (<what is unverified>) |
| 3 | P3 | G1 | <...> | <...> | <...> | parked: hold by <Owner> "<their words>" <date> |
| 4 | P4 | G1 | <...> | <...> | <...> | parked: waits for <lever> (<why it cannot move the gap first>) |

## Open questions
- <Unknown that could change the plan and who can settle it.>
```

### docs/SOTA.md

```markdown
# SOTA

## Baseline
<G0's reference value, conditions and source. Searched on <date>.>

## Current best
<Metric, value, receipt, date and conditions.>

## Comparisons
| Method | Conditions | Result | Evidence |

## Prior work
| Work | Relevance (subgoal) | Reused, or why not | Source status (full text read / abstract checked / from memory) |
```

### docs/FINDINGS.md

Keep measured quantities, comparisons still needed for a decision (with recipe and fidelity), exact negative recipes and failures with non-obvious causes. Changing a measurement makes due every RULINGS judgment resting on it: search RULINGS for it in the same change and grill the owner on those.

```markdown
# Findings
Class is measured, static (counted from code/spec), model (conditional estimate) or official (external verdict).
| Quantity | Value ± uncertainty | Scope | Class | Receipt |

## Resource use
| Resource | Limit (source) | Used | Share of limit | Receipt |

## Closed recipes
| Recipe tested | Result | Mechanism | Leaves open | Receipt |

## Failures
| Symptom | Cause | Avoid / fix | Cost | Receipt |
```

### docs/RESOURCES.md

Keep allowances only. Use plain Markdown overrides such as `Add subagent model: gpt-6-astra`, `Remove subagent model: claude-sonnet-5-5`, `Replace subagent models: gpt-6.1-sol` or `Replace server dragon: CPU allowed; GPU IDs 1, 2`. Name the replacement scope (one host or a whole category) and cite the owner's words (R-<id>) or the external source for each override. Unmentioned hosts and categories inherit, even if the project file is absent. `Replace subagent models: none` allows no subagents. Inventory entries grant no permission.

```markdown
# Resources

Inherit the owner's global servers and models. No project overrides.
```

### docs/reference/environment.md (when needed)

Move setup, access, cache, artifact and consumer details here from RESOURCES and fix inbound links. Link from AGENTS.md only when this file exists.

```markdown
# Environment
Serves: G<k>. See [RESOURCES](../RESOURCES.md) for allowances.

## Setup
<Fastest path from a fresh checkout to a running experiment, with commands, caches and seeds to reuse.>

## Inventory
| Resource | Use for | Access and non-obvious limits |

## Consumers
List outside files agents read for this project. Link from them to rules.
- `<absolute path or glob>`
```

### docs/reference/<topic>.md

Give each durable domain topic its own file.

```markdown
# <Topic>
Serves: G<k>. <When to read this.>
```

### docs/reference/style.md (only when the project ships documents)

```markdown
# Deliverable style
Serves: G<k>. Read before drafting or reviewing any <report / spec / deck>.
- Template: <path> governs fonts, numbering and sections.
- Language: <language mix and register>.
- Terms: <fixed translations and names>.
- Banned: <phrasing the owner has rejected>.
- Argument: <path to the storyline drafts are rewritten from: the problem and why it is hard, the key idea, each claim with its result and figure, the abstract>.
- Review: Have a different model read once against this file before <Owner> sees a draft with a changed argument. Apply fixes without another review.
```

### FOCUS.md (per lane)

```markdown
# FOCUS — <lane>
Serves: G<k>
State: <one paragraph>
Next step: <one action>
Its check: <how to verify it>
Resources: <what the lane uses and leaves idle>
Blocker: <none | named>
```
