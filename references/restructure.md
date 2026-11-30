# Restructure

Use the [cold read](../SKILL.md#tools) to judge whether the boot path conveys G0 and gets agents working as the owner intends.

## 1. Scope and safety

- Find the repo root, branch and commit conventions, and live writers. If agents share the checkout, work in a branch or worktree and land one change.
- Inventory each doc and external equivalent (lane preambles, briefs, supervisor prompts, project memory under `~/.claude` or `~/.codex`) by path, lines, bytes, commit count and last change.
- Find inbound references before moving docs: `rg -n -g '*.{py,sh,rs,ts,js,json,toml,yaml,md}' -e '<DOC>.md' -e '<section title>' <roots>`.

## 2. Resources and the loop first

- Resolve global and project allowances first. Follow the [environment template](doc-set.md#docsreferenceenvironmentmd-when-needed), measure usable capacity and headroom for planning, and time each setup step.
- Measure the experiment loop (edit → build → run → read → decide), including dependencies, serial work that could run in parallel and idle resources. Write the [Now budget](doc-set.md#docsplanmd) and rank the bottleneck fix.
- Map the system: every stage between a change and the score (build, host, device, upload, grader, final re-run), what may change at each and each limit's current use. Most work crowds one stage; the rest are levers too.
- Write the [score and ceiling](doc-set.md#docsgoalmd) from the official rules and datasheets alone.
- Build Levers from the system map, the plan, FINDINGS, SOTA and literature. Bound potential with an oracle, decomposition or step curve where available, or mark it unknown. A component's share of the gap is a prior for a lever that compensates elsewhere. A first unoptimized implementation leaves potential unknown until a claim review verifies it expresses the idea.
- Have a fresh agent build a lever list from GOAL, SOTA and FINDINGS before reading PLAN. Reconcile the lists, rerank against the gap, and park levers that cannot materially close it behind those that can.

## 3. Build the goal tree

- Take G0 from the owner's words and fill [Target](doc-set.md#docsgoalmd) from SOTA and the owner. Ask if the owner has not sized the target and offer no example value. Derive subgoals from G0 and live work, ranked by expected contribution.
- Map each doc, section and work item to its subgoal. Delete what serves none and ask about anything that might matter.
- Delete code, tools, configs and data with no live consumer. Check references in code, scripts, manifests and docs and use by running lanes or sessions. List live dependencies for the owner.
- Search the web for the baseline and published state of the art and write SOTA's Baseline.

## 4. Extract and classify

Read each doc in full. Route facts by the [doc set](doc-set.md#skeletons) and apply these decisions:

- Recover exact words for every attribution, from the doc's quote, then `scripts/find_quotes.py '<keyword>' --project <repo-name> --since <date>`, then `git log -S'<phrase>' -p`. Use the owner's messages or the question-tool label they selected. Treat question text, option descriptions, unchosen defaults and agent-written briefs, prompts and instructions as agent context.
- Record sourced standing decisions in RULINGS. Ask about missing words and correct and report misattributions. Record both sides of conflicts between owner statements or with G0 and ask which reflects intent. A one-case exception leaves the standing rule in place.
- Ask whether to keep a recorded one-time instruction or any rule lacking the owner's confirmation. Drop it unless confirmed. Propose removing ritual owner rules and retain them pending confirmation. Report each rule classification.
- Remove requirements without an owner or external source after checking the transcripts. Record them under RULINGS' Dropped agent rules and retain useful practices in AGENTS.md only as defaults.
- Move negative results to FINDINGS. Return closures lacking a mechanism or verified implementation to PLAN as `parked: implementation suspect`. Keep superseded results only as comparisons with the recipe, fidelity and values a pending decision needs.

## 5. Ask the owner

Use the [grill](grill.md) for unresolved questions, including uncertain hard-limit classifications and proposed rule removals. Ask about unconfirmed rules in one multi-select question, one rule per option. In a noninteractive run (delegation or `codex exec`), report questions and finish independent work. Leave unresolved limits open.

## 6. Rewrite

- Use the [skeletons](doc-set.md#skeletons). Move retained facts and preserve receipt paths and commit IDs verbatim. Use `git mv` for root owner docs and move domain references to `docs/reference/`.
- Salvage durable facts before deleting superseded or completed material, including old history files. In the report, name the last commit from which `git show <sha>:<file>` recovers it.
- Fold `CLAUDE.md`, `.claude/CLAUDE.md` and `CLAUDE.local.md` into AGENTS.md or their owning docs. Delete them except for a one-line `CLAUDE.md` containing `@AGENTS.md` where a client needs it. Put the start link at the top of AGENTS.md.
- Fix inbound links, parsers and briefs in the same change. Remove other stubs and aliases. List all outside consumer files, including agent memory and global instructions, in environment.md's Consumers. Replace restated rules with links and prune duplicate rules from memory while keeping operating facts. Move a fact or owner preference that other clients need out of one client's private memory into its owning doc: an agent reads only what its own client loads. Back up unversioned files temporarily before editing.
- Report any enforcement that gives no message at the point of use.

## 7. Validate

- Run `python3 scripts/check_docs.py <repo> --owner <Owner>` and fix real defects. Verify links and ruling IDs, and run a check or `--help` for each tool that read a moved doc.
- Do the [cold read](../SKILL.md#tools) with a fresh subagent, fix misreadings and re-ask only the misread items.
- Show the owner a table of every old CONSTRAINTS rule and its disposition (hard limit, confirmed owner rule with confirmation, merged with destination, proposed removal or dropped with reason).

## 8. Land

Commit per repo convention, naming the restructure and the last commit holding the old docs. Merge or push only as authorized. Keep working artifacts outside the repo or in the report. Apply per-run limits only to that run.
