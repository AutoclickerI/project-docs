# Grill

Settle intent before work starts/turns or when decisions are due ([RULINGS](doc-set.md#docsrulingsmd)).

## Before asking
- Start independent work first; delete stale/done due entries before asking.
- Look up every answerable fact in code, logs, transcripts, specs, and the web; ask only for intent, trade-offs, and owner authority.
- Order open decisions as a dependency tree (ask roots that change the most work first).

## How to ask
- Always use the question tool (never chat text). Batch up to 4 independent questions per call; ask dependent questions sequentially.
- One decision per question/option; put `(Recommended)` first with its reason; no self-set dates, phases, holds, or trivial yes/no.
- Quote due decisions with date and recommend keep/change/drop; surface conflicts with both sides quoted.
- Stop once no open decision changes current/next work. Record settled answers immediately in `RULINGS.md` (`Confirmed:` date + effect) and update owning docs in the same change.

## Question triggers (ask only what files leave open)
- Single success metric for `G0`, grader formula/thresholds, and current vs target value.
- Subgoal ranking, hard external limits, open boundary cases, and resources beyond inventory.
- Unconfirmed owner rules, misattributed quotes, conflicting past statements, or ambiguous terms/deliverable templates.
