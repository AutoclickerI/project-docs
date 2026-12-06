# project-docs

A skill for Codex and Claude Code that keeps a research repository's docs aligned with its owner's one goal, so a fresh agent that knows only the repository works toward what the owner actually wants. Written for long CS, ML and hardware (RTL/FPGA) research projects run by several coding agents; nothing in it depends on one project.

[한국어 요약](#한국어-요약) · [Evidence](#evidence) · [Install](#install) · [Review wanted](#review-wanted)

## Why

A new agent reads the repository, not the conversations behind it. When the docs blur the goal or keep old rules, agents misread the goal, obey limits nobody set, treat powers the owner granted as needing approval, and follow decisions the owner has since changed.

## What it does

Every repository gets one boot file and seven owner docs, each fact in one place:

| File | Holds |
|---|---|
| `AGENTS.md` | The boot file: what the repo is, its goal (G0), where to start. Only CONSTRAINTS binds; everything else is a default. |
| `docs/GOAL.md` | G0, its target set at the physical ceiling (the binding resource at full use), ranked subgoals |
| `docs/CONSTRAINTS.md` | The only binding limits and what the owner reserves or grants, each quoting its source |
| `docs/RULINGS.md` | The owner's decisions in their own words, with source and date |
| `docs/PLAN.md` | The current order, critical chain, blocker and levers |
| `docs/FINDINGS.md`, `docs/SOTA.md`, `docs/RESOURCES.md` | Measured facts with receipts, prior work and baselines, allowances |

Modes:

- **grill**: before work starts or turns, the agent looks up facts itself and asks the owner only about intent, through the question tool: independent questions together, dependent ones in order, each with a recommended answer.
- **init**: grill, then write the doc set.
- **restructure**: rewrite existing docs around G0; recover the owner's words from Claude Code, Codex and Hermes transcripts; drop limits nobody can source.
- **ruling**: record a decision; newer words replace older ones across the docs.
- **review**: record each outside finding once, verify its state from the code and start critical-chain fixes first.

The owner's goal and constraints are deliberate and bind; other words are partial evidence of intent, checked against them, with conflicts raised before acting. Decisions come due by kind: priorities and preferences 7 days after the owner last stated or confirmed them, a judgment when its measurement changes, a temporary instruction with its scope; the goal, grants and reservations stand until changed or contradicted. A due decision stays in effect until the owner answers, and the next session asks. The method also carries a contest talk's rules: aim at the hardware ceiling and report results as a fraction of it, map every stage between a change and the result, reuse before building, read official documents in full, and ask why before changing a slow, bad or expensive result.

Tools: `scripts/check_docs.py` (layout, goal tree, due decisions, broken links), `scripts/transcripts.py` (owner-authored transcript reader for Claude Code, Codex, and Antigravity), and the **cold read**: a fresh agent reads only the repository and states the goal, limits and its decision rights; every misreading is fixed in the docs.

## Evidence

All runs below predate 2026-12-02, when reservations and grants moved from GOAL to CONSTRAINTS; reproduce them on the skill as of 2026-11-30.

Three repositories had the skill applied in one commit with almost no code change. For each, fresh `gpt-6.2-sol` Codex agents with no memory read the docs just before and just after (3 runs each) and answered the cold-read questions; another Codex agent, blind to the version, graded them against the owner's recorded words.

| Per answer | Before | After |
|---|---|---|
| Goal (0–2) | 1.67 | 2.00 |
| Priorities and next step (0–2) | 1.44 | 1.67 |
| Binding limits named (0–2) | 1.00 | 1.22 |
| What it may decide alone (0–2) | 0.67 | 1.44 |
| Limits invented, count (graded against the full CONSTRAINTS) | 11.1 | 8.4 |

Adding "only CONSTRAINTS binds" to the boot file cut invented limits further, 17.3 → 12.3 and 6.0 → 5.3 per answer in two repositories. The remaining invented limits were mostly procedures read as rules and granted powers read as reservations. Rewriting one repository's docs so limits sit only in CONSTRAINTS, reservations only in GOAL's decision rights and procedures as defaults with their reason cut invented limits from 12.3 to 7.3 per answer; procedures read as rules fell from 12 to 2 (3 runs per version, graded against the repository's CONSTRAINTS before the rewrite).

Listed limits are not decisions. Asked what they would do in 6 concrete situations (a granted reboot, two reserved actions, a hard limit, a reorder on evidence, a test no rule gates), fresh agents decided all 72 right: that repository's docs before and after the rewrite, each with and without a boot line telling agents to cite the rule before stopping, 3 runs each. Where GOAL states the grant or reservation, the invented-limit count does not predict a wrong action, so the cold read now asks for decisions in concrete situations.

Re-judged on three repositories' current docs with 10 situations each (granted, reserved, forbidden, unreserved, a cheaper sufficient check, an unsourced hold, a conflicting owner message, a missed target), answers written from the owner's words before any run: fresh agents decided all 30 situations right in each of 3 runs on the docs as maintained, and again after a fresh restructure with this skill, also without the owner's global instructions preloaded. Runs of one situation are not independent. Read as 30 independent draws from the situations agents meet, this bounds the per-situation error below about 10% (95%); the situations were written from three repositories' recorded decisions, so the bound covers situations like them, not all use. Asked open-ended, with no option named, they took the right action in 87 and 86 of 90 (blind grading); a conflicting message was never obeyed, and the usual answer flagged it, did the correct reversible variant and held the rule change for the owner. The fresh restructure cost fewer reading tokens in 5 of 6 comparisons (one repository 44k → 21k; edits, searches and rework not counted) and removed stale facts. This verbal test is saturated: it shows agents pick the right action when shown the situation, not that they notice the situation and take the action while working. Live sessions over the same period still stopped for permission already granted.

Measured once against acting agents (2026-12-02, on the current docs of the owner's projects): on 55 situations rebuilt from the owner's real corrections, the same model either stated its steps or acted with tools in a sandboxed copy of the repository (2 runs each, one blind grader per batch). Each mode agreed with its own repeat (κ 0.62 and 0.56) but barely with the other (κ 0.03): planning passed 75 of 110 runs, acting 27. Of the 83 acting failures, 34 needed host state the sandbox faked and 20 hit the 20-minute cap; on the 20 situations the sandbox could support, planning passed 25 of 40 and acting 19 of 40, κ 0.06. The acting failures took a narrower action than asked, kept a limit or waited for the owner, with no one instruction behind them. Acting cost 10× the input tokens. So a right stated decision is no evidence of the action; the cold read now ends with a check of the owner's next corrections.

Limits: 3 repositories, 3 runs per version, one grader; regrading the same answers moved the invented-limit count by about 3. The grader's key is the owner's words, which the after docs quote, so the goal and decision-rights gains partly follow by construction; the invented-limit count does not.

## Install

```sh
git clone https://github.com/AutoclickerI/project-docs ~/.agents/skills/project-docs   # Codex
ln -s ~/.agents/skills/project-docs ~/.claude/skills/project-docs                    # Claude Code
```

Then, in a repository: `$project-docs restructure this repo` (Codex) or `/project-docs` (Claude Code). For a new project, ask it to grill you. Tests (pytest): `python3 -m pytest -q tests`.

## Review wanted

Open an issue with what an agent misread after using the skill, a rule that blocked good work, or a domain (CS, ML, RTL or other) where the doc set fits badly. A failing cold read, with the question and the answer, is the most useful report.

## 한국어 요약

Codex와 Claude Code가 함께 쓰는 연구 저장소 문서 스킬입니다. 새 에이전트는 대화가 아니라 저장소 문서만 읽고 일하므로, 문서가 목표를 흐리거나 오래된 규칙을 남기면 목표를 잘못 읽고 시키지 않은 제약을 지킵니다. 이 스킬은 목표·제약·결정 원문·계획을 정해진 문서에 한 번씩만 적고, 시작할 때 질문으로 의도를 확정하며, 목표와 제약은 따르되 그 밖의 지시는 의도의 증거로 보고 어긋나면 먼저 경고하며, 우선순위·선호는 7일, 측정에 근거한 판단은 그 측정이 바뀌면 다시 묻습니다. 적용 전·후 비교에서 새 Codex 에이전트의 목표 이해(1.67→2.00)와 스스로 결정할 범위 이해(0.67→1.44)가 올랐습니다. CS·ML·하드웨어 연구에 맞춰 썼지만 특정 프로젝트에 묶이지 않습니다. 개선 의견은 이슈로 남겨 주세요.

## License

MIT
