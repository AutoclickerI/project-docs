# Grill

Settle the owner's intent before work starts or turns: a wrong decision costs one question here and a lane of work later. The owner's intent changes, so decisions come due and are asked again.

## When

- A project starts, or its goal, direction or scope changes.
- The owner asks to be grilled or interviewed.
- A decision is due by its kind ([RULINGS](doc-set.md#docsrulingsmd); `scripts/check_docs.py` lists those due by age). Start the work that does not depend on the answer first, since the question tool waits for the owner, then ask. A due decision stays in effect until answered.

## Before asking

- Delete due entries that are stale or superseded, or whose effect is done, and ask only about the rest.
- Look up every fact yourself in files, code, data, transcripts and the web. Ask only for intent, trade-offs and authority only the owner can supply.
- Set up the environment and inventory usable resources, access, quotas, capacity and idle resources. Search the web for the baseline and published state of the art for G0's metric.
- Read each external rule in full at its source. List prohibitions and open boundary cases under the widest defensible reading.
- Write the open decisions as a tree: each names the decisions that depend on it.

## How to ask

- Ask through the question tool, never in chat text: an owner away from the screen misses a question in chat. Put independent questions (no answer changes another) in one call, up to the tool's limit, each answered on its own; ask a dependent question only after its parent is answered. Ask next whichever open decision has its parents settled and changes the most work.
- Ask a question only when its answer changes current or next work; hold the rest until it would.
- One decision per question and per option, with your recommended answer and its reason. No self-set date, phase or hold inside any option.
- Name the plan's weakest premise and what the field calls the problem whenever either changes the answer.
- For a due decision, quote it with its date and recommend keep, change or drop by today's evidence: drop when its effect is done, no live work uses it, or it follows from G0 and good practice.
- Surface conflicts with earlier answers, the goal tree or hard limits immediately. Quote both sides, explain the conflict and ask what reflects intent.
- Stop when no decision is open and you can predict the next answer. Write the settled decisions back as a short numbered list.

## Recording

- Record each answer in RULINGS at once, in the owner's words, with its date in `Confirmed:`. A confirmation updates that date. A change replaces the entry and rewrites its effects across the docs in the same change. A drop deletes the entry and its effects; git keeps the text.
- Record only decisions that G0 and good practice do not already settle: the goal, ranking, rules and answers to open questions. Ownership, simplicity that keeps performance, and dropping ritual work are practice, not rulings.
- Ask for explicit confirmation of a standing rule and leave dropped rules out.

## Question bank (pick what the files do not already answer)

- What single result makes G0 a success? Is the target a milestone?
- Which documents define the rules and the platform? If an external grader scores the result, what is its formula and which terms are thresholds or pass/fail?
- Where is the metric now, what value wins, who sets it and how much gain is needed? Ask without suggesting a number.
- What must happen for G0? Does <ranking> order those subgoals correctly? How, when and by whom will each be judged? What evidence suffices?
- Which external rules or protections for others, shared resources, safety or your authority bind above G0?
- Rule <n> says <quote>. Does it allow <case> for <reason>, or should we ask <organizer>?
- Beyond <inventory>, what else may we use, including resources that look off-limits?
- Should any items in <list> be standing owner rules below G0?
- What related work is out of scope? What may agents decide alone, what is pre-authorized and what requires your decision?
- Should any unsourced rules in <list> become your rules before we drop the rest?
- The docs attribute <claim> to you. I found <quote | nothing>. Is that attribution right?
- You said <A> on <date> and <B> on <date>, which conflict because <reason>. Which reflects your intent?
- Does <term> mean <reading A> or <reading B>?
- For documents, what template, language mix and terms apply? Which phrases have you rejected? Who reviews before you see a draft?
- What uncertainty could change the plan, and who can settle it?
