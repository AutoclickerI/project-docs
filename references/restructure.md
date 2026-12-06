# Restructure

1. **Scope & safety:** Work in a branch/worktree if shared; inventory all docs, briefs, and external memory files; check inbound references with `rg`.
2. **Resources & loop first:** Measure live capacity and the edit→build→run→verify loop; write the `PLAN Now` bottleneck; compute the physical/grader ceiling and build a fresh lever list from `GOAL`/`SOTA`/`FINDINGS`.
3. **Goal tree & pruning:** Align `G0` and ranked subgoals; delete docs, tools, and configs with no live consumer; search web for current SOTA baseline.
4. **Extract & classify:** Recover exact owner quotes from transcripts (`scripts/transcripts.py`) or `git log`; move unconfirmed/agent-invented limits out of `CONSTRAINTS` (record in `RULINGS` Dropped agent rules); move negative recipes to `FINDINGS` (reopen unverified closures in `PLAN`).
5. **Grill:** Resolve open intent, conflicts, and unconfirmed rules via [grill](grill.md).
6. **Rewrite:** Apply [doc-set skeletons](doc-set.md); fold `CLAUDE.md` into `AGENTS.md` (leaving at most `@AGENTS.md`); fix inbound links and prune duplicated rules from client memory.
7. **Validate:** Run `python3 scripts/check_docs.py <repo>` (0 errors) and one fresh-agent [cold read](../SKILL.md#tools); fix misread sentences and re-test only those.
8. **Land:** Commit naming the restructure and last pre-restructure SHA; push/merge only as authorized.
