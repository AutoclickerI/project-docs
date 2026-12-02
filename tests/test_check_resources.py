"""Resource docs stay minimal; environment details remain optional and off the boot path."""
import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_docs.py"
spec = importlib.util.spec_from_file_location("check_docs_resources", SCRIPT)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "global").mkdir()
    contents = {
        "AGENTS.md": "# AGENTS\nOwner: Ada\nStart with [PLAN Now](docs/PLAN.md#now). Limits: docs/CONSTRAINTS.md, "
                     "read when unsure. Resources: docs/RESOURCES.md, read when choosing a host.\n"
                     "On demand: docs/GOAL.md.\n",
        "docs/GOAL.md": "# Goal\n## Direction\nFinish the checker.\n## G0 — Verify docs\n"
                        "## Target\nAll fixtures pass.\n## G1 — Check resources\n",
        "docs/CONSTRAINTS.md": "# Constraints\n## Hard limits\nNone.\n## Decision rights\nNone reserved.\n"
                               "## Boundary cases\nNone.\n",
        "docs/RULINGS.md": "# Rulings\n",
        "docs/PLAN.md": "# Plan\n## Now\n- **Order**: 1. the checker.\n- **In flight**: the checker.\n"
                        "## Levers\nCheck the layout.\n"
                        "## Ranked work\n| Item | Serves | State |\n|---|---|---|\n"
                        "| Check docs | G1 | active |\n",
        "docs/SOTA.md": "# SOTA\n## Baseline\nCurrent checker.\n",
        "docs/FINDINGS.md": "# Findings\n## Closed recipes\nNone.\n## Failures\nNone.\n",
        "docs/RESOURCES.md": "# Resources\nInherit [global resources](../global/RESOURCES.md); "
                             "no project overrides.\n",
        "global/RESOURCES.md": "# Resources\nAllowed: local CPU.\n",
    }
    for name, body in contents.items():
        (root / name).write_text(body)

    # Host instructions must not affect fixtures; checks inside the fixture remain real.
    monkeypatch.setattr(checker, "GLOBAL_FILES", [])
    inherited_boot_files = {parent / name for parent in tmp_path.parents for name in checker.CLAUDE_FILES}
    is_file = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda path: path not in inherited_boot_files and is_file(path))
    return root


def run_checker(repo, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(repo)])
    with pytest.raises(SystemExit) as result:
        checker.main()
    return result.value.code, capsys.readouterr().out


def environment(repo, body):
    path = repo / "docs/reference/environment.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("# Environment\nServes: G1\n" + body)
    return path


def test_minimal_inherit_only_resources_pass_full_checker(repo, monkeypatch, capsys):
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0
    assert "summary: 0 error(s), 0 warning(s)" in output
    assert not (repo / "docs/reference/environment.md").exists()


@pytest.mark.parametrize("name", ["docs/CONSTRAINTS.md", "docs/RESOURCES.md"])
def test_each_boot_reference_is_required(repo, monkeypatch, capsys, name):
    agents = repo / "AGENTS.md"
    agents.write_text(agents.read_text().replace(name, "omitted"))
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 1
    assert f"AGENTS.md does not point to {name}" in output
    assert "summary: 1 error(s), 0 warning(s)" in output


def test_goal_is_read_on_demand_not_required_at_the_top(repo, monkeypatch, capsys):
    agents = repo / "AGENTS.md"
    agents.write_text(agents.read_text().replace("On demand: docs/GOAL.md.\n", ""))
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "GOAL" not in output
    assert "summary: 0 error(s), 0 warning(s)" in output


def test_late_resource_boot_reference_is_accepted(repo):
    agents = repo / "AGENTS.md"
    agents.write_text("Start with docs/PLAN.md#now. Limits: docs/CONSTRAINTS.md.\n" + "\n" * 14 +
                      "Read docs/RESOURCES.md.\n")
    report = checker.Report()
    checker.check_boot(repo, report)
    assert report.items == []


def test_missing_doc_of_the_set_warns(repo, monkeypatch, capsys):
    (repo / "docs/RESOURCES.md").unlink()
    report = checker.Report()
    checker.check_layout(repo, report)
    assert report.items == [("WARN", "layout", "missing docs/RESOURCES.md (the set has seven docs)")]
    (repo / "docs/SOTA.md").unlink()
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "missing docs/SOTA.md (the set has seven docs)" in output
    assert "summary: 0 error(s), 2 warning(s)" in output


def test_repo_claude_file_still_blocks_boot(repo):
    (repo / "CLAUDE.md").write_text("Conflicting boot file.\n")
    report = checker.Report()
    checker.check_boot(repo, report)
    assert report.count("ERROR") == 1
    assert "makes Claude Code read it instead of AGENTS.md" in report.items[0][2]


@pytest.mark.parametrize("titles", [(), ("Setup",), ("Inventory",), ("Setup", "Inventory")])
def test_optional_environment_requires_setup_and_inventory_when_present(repo, titles):
    environment(repo, "".join(f"## {title}\nLocal details.\n" for title in titles))
    report = checker.Report()
    checker.check_sections(repo, report)
    assert report.items == [
        ("WARN", "sections", f"docs/reference/environment.md has no '## {title}' section")
        for title in ("Setup", "Inventory") if title not in titles
    ]


@pytest.mark.parametrize("title", ["Setup", "Inventory", "Consumers"])
@pytest.mark.parametrize("heading", ["## {title}", "### {title} details"])
def test_resource_detail_headings_warn_to_move_to_environment(repo, title, heading):
    resources = repo / "docs/RESOURCES.md"
    resources.write_text(resources.read_text() + heading.format(title=title.lower()) + "\n")
    report = checker.Report()
    checker.check_sections(repo, report)
    assert report.items == [("WARN", "resources", f"docs/RESOURCES.md has a '## {title}' section; "
                             "move it to docs/reference/environment.md")]


def test_resource_prose_can_mention_environment_sections(repo):
    resources = repo / "docs/RESOURCES.md"
    resources.write_text(resources.read_text() + "Setup, Inventory and Consumers live in environment.md.\n")
    report = checker.Report()
    checker.check_sections(repo, report)
    assert report.items == []


def test_consumer_discovery_uses_only_environment_section_with_globs_and_deduplication(repo, tmp_path):
    consumers = tmp_path / "consumers"
    consumers.mkdir()
    first, second = consumers / "a.md", consumers / "b.md"
    for path in (first, second, tmp_path / "before.md", tmp_path / "after.md"):
        path.write_text("Consumer.\n")
    environment(repo, f"## Setup\n`{tmp_path / 'before.md'}`\n## Inventory\n"
                      f"## Consumers\n- `{consumers}/*.md`\n- `{first}`\n"
                      f"- `{consumers}`\n- `{tmp_path / 'missing.md'}`\n"
                      f"## Other\n`{tmp_path / 'after.md'}`\n")
    assert checker.consumer_paths(repo) == [first, second]


@pytest.mark.parametrize("legacy", ["AGENTS.md", "docs/RESOURCES.md", "docs/GOAL.md"])
@pytest.mark.parametrize("has_environment", [False, True])
def test_legacy_consumer_locations_are_never_used(repo, tmp_path, legacy, has_environment):
    consumer = tmp_path / "legacy.md"
    consumer.write_text("Read GOAL.md.\n")
    doc = repo / legacy
    doc.write_text(doc.read_text() + f"\n## Consumers\n- `{consumer}`\n")
    if has_environment:
        environment(repo, "## Setup\n## Inventory\n")
    assert checker.consumer_paths(repo) == []
    report = checker.Report()
    checker.check_consumers(repo, report, {})
    assert report.items == []


def test_environment_consumers_are_scanned_for_dead_paths_and_dropped_rules(repo, tmp_path, monkeypatch, capsys):
    consumer = tmp_path / "consumer.md"
    missing = repo / "docs/reference/missing.md"
    consumer.write_text(f"Read GOAL.md.\nRead {missing}.\nWait overnight.\n")
    environment(repo, f"## Setup\nLocal checkout.\n## Inventory\nLocal CPU.\n## Consumers\n- `{consumer}`\n")
    (repo / "docs/RULINGS.md").write_text(
        "# Rulings\n## Dropped agent rules\n| Rule | Match |\n|---|---|\n| Waiting | `wait overnight` |\n")
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0
    assert "scanned 1 consumer file(s), 1 dropped-rule pattern(s)" in output
    assert f"moved or missing doc: {consumer}:1: GOAL.md (now docs/)" in output
    assert f"moved or missing doc: {consumer}:2: {missing} does not exist" in output
    assert f"dropped rule restated: {consumer}:3: 'Wait overnight' (Waiting)" in output
    assert "summary: 0 error(s), 3 warning(s)" in output


@pytest.mark.parametrize("capacity", ["64 cores", "128 GB RAM", "40 GiB free", "Usage (80%)"])
def test_resources_live_capacity_warnings_remain(repo, capacity):
    (repo / "docs/RESOURCES.md").write_text(f"# Resources\n{capacity}\n")
    report = checker.Report()
    checker.check_live_numbers(repo, report)
    assert report.items == [("WARN", "resources", "1 line(s) with live capacity or usage numbers, "
                             "e.g. docs/RESOURCES.md:2; measure them when needed instead")]


def test_broken_inherited_resource_link_still_fails(repo, monkeypatch, capsys):
    (repo / "global/RESOURCES.md").unlink()
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 1
    assert "docs/RESOURCES.md:2 links to missing ../global/RESOURCES.md" in output
    assert "summary: 1 error(s), 0 warning(s)" in output


def test_plan_without_a_now_block_warns(repo, monkeypatch, capsys):
    plan = repo / "docs/PLAN.md"
    plan.write_text(plan.read_text().replace("## Now\n- **Order**: 1. the checker.\n- **In flight**: the checker.\n", ""))
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 1
    assert "docs/PLAN.md has no '## Now' block" in output
    assert "AGENTS.md:3 links to missing heading docs/PLAN.md#now" in output
    assert "summary: 1 error(s), 1 warning(s)" in output


def test_now_block_is_first_and_linked_from_agents(repo, monkeypatch, capsys):
    plan, agents = repo / "docs/PLAN.md", repo / "AGENTS.md"
    body = plan.read_text()
    agents.write_text(agents.read_text().replace("[PLAN Now](docs/PLAN.md#now)", "PLAN"))
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "WARN   now          AGENTS.md does not link docs/PLAN.md#now, where an agent starts" in output
    agents.write_text(agents.read_text().replace("Start with PLAN.", "Start with [PLAN Now](docs/PLAN.md#now)."))

    now = "## Now\n- **Order**: 1. the checker.\n- **In flight**: the checker.\n"
    plan.write_text(body.replace(now, "").replace("## Ranked work", now + "## Ranked work"))
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 1 and "'## Now' is not PLAN's first section" in output

    plan.write_text(body + "## Critical path\nBuild, run, read.\n## Status\nOn track.\n")
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "has '## Critical path', '## Status' beside Now" in output

    plan.write_text(body.replace(now, now + "- parked item\n" * 200))     # no size budget (R-20261105-1)
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "summary: 0 error(s), 0 warning(s)" in output


def test_structure_suggestions_are_info(repo, monkeypatch, capsys):
    plan, findings = repo / "docs/PLAN.md", repo / "docs/FINDINGS.md"
    plan.write_text(plan.read_text().replace("| Check docs | G1 | active |", "| Check docs | G1 | done |")
                    + "## Queue\n| Item | State |\n|---|---|\n| Tidy | next |\n")
    findings.write_text(findings.read_text() + "| Recipe tested | Result |\n|---|---|\n| A | worse |\n")
    reference = repo / "docs/reference/notes.md"
    reference.parent.mkdir()
    reference.write_text("# Notes\nNo subgoal line.\n")
    report = checker.Report()
    ids = checker.goal_ids(repo, report)
    checker.check_plan(repo, report, ids)
    checker.check_closed(repo, report)
    checker.check_serves(repo, report, {reference: reference.read_text()})
    assert [(level, area) for level, area, _ in report.items] == [("INFO", "plan"), ("INFO", "plan"), ("INFO", "goal")]
    assert "state is not active" in report.items[0][2]
    assert "closed-recipes table has no 'mechanism' column" in report.items[1][2]
    assert "no 'Serves: G<k>' line" in report.items[2][2]
    plan.write_text("# Plan\n## Now\n- **Order**: 1.\n| Item | State |\n|---|---|\n| Tidy | next |\n")
    report = checker.Report()
    checker.check_plan(repo, report, ids)
    assert report.items == [("INFO", "goal", "docs/PLAN.md has no table with a 'Serves' column; tie each item to a subgoal")]


def test_plan_rows_may_serve_a_lettered_subgoal_or_a_separate_project(repo, monkeypatch, capsys):
    goal, plan = repo / "docs/GOAL.md", repo / "docs/PLAN.md"
    goal.write_text(goal.read_text() + "| Rank | ID | Subgoal |\n|---|---|---|\n| 0 | GF | Freeze |\n")
    (repo / "docs/paper").mkdir()
    (repo / "docs/paper/GOAL.md").write_text("# Paper goal\n")
    plan.write_text(plan.read_text() + "| Freeze the set | GF | active |\n| Write it up | paper | active |\n")
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 0 and "serve no subgoal" not in output
    plan.write_text(plan.read_text() + "| Tidy | later | active |\n")
    status, output = run_checker(repo, monkeypatch, capsys)
    assert "1 plan row(s) serve no subgoal" in output


def test_decisions_expire_after_max_age(repo, monkeypatch, capsys):
    import datetime as dt
    today = dt.date.today()
    old = (today - dt.timedelta(days=9)).strftime("%Y%m%d")
    fresh = today.strftime("%Y%m%d")
    (repo / "docs/RULINGS.md").write_text(
        f"# Rulings\n## R-{old}-1 — old\n> keep it\n- Source: chat\n"
        f"## R-{old}-2 — reconfirmed\n> also\n- Source: chat\n- Confirmed: {today.isoformat()}; in the words\n"
        f"## R-{fresh}-1 — new\n> new\n- Source: chat\n")
    _, out = run_checker(repo, monkeypatch, capsys)
    assert f"1 priority, preference or untyped decision(s) last stated or confirmed over 7 days ago (R-{old}-1)" in out


def test_goals_grants_and_reservations_do_not_age(repo, monkeypatch, capsys):
    import datetime as dt
    old = (dt.date.today() - dt.timedelta(days=30)).strftime("%Y%m%d")
    (repo / "docs/RULINGS.md").write_text(
        f"# Rulings\n## R-{old}-1 — grant\n> do it\n- Source: chat\n- Kind: grant\n"
        f"## R-{old}-2 — goal\n> aim\n- Source: chat\n- Kind: goal\n"
        f"## R-{old}-3 — steer\n> faster\n- Source: chat\n- Kind: preference\n")
    _, out = run_checker(repo, monkeypatch, capsys)
    assert f"1 priority, preference or untyped decision(s) last stated or confirmed over 7 days ago (R-{old}-3)" in out


def test_unknown_ruling_kinds_warn(repo):
    (repo / "docs/RULINGS.md").write_text(
        "## R-20261101-1 — typo\n- Kind: prefernce\n"
        "## R-20261101-2 — measured\n- Kind: judgment (rests on latency)\n"
        "## R-20261101-3 — scoped\n- Kind: temporary (until review)\n")
    report = checker.Report()
    checker.check_due(repo, report, 7, date(2026, 11, 30))
    [(level, _, message)] = report.items
    assert level == "WARN" and "R-20261101-1" in message and "prefernce" in message


def test_a_confirmation_is_a_yes_without_a_no_or_doubt_outside_quotes():
    for value in ('2026-11-30; in the words', '2026-11-24, "do not constrain the method"', '2026-10-23, the selected option.',
                  '2026-12-01. Asked whether to flag stalls, he answered "No, I track it".',
                  '2026-12-01; “아니요, 유지 (Recommended)”', '2026-12-01; "Keep the boundary open"'):
        assert checker.confirmed_line(f"- Confirmed: {value}\n") == value
    for value in ("2026-12-01", "decision deferred", '2026-12-01; " "', '2026-02-30; "Keep it"',
                  "", "-", "in the words.", "2026-12-01; yes", "2026-12-01, OK.", "“nothing changes”", '"2026-12-01"',
                  "not yet, 2026-11-29", "2026-11-29; no, do not make this a rule",
                  "2026-11-29; none", "2026-11-29; N/A", "2026-11-29; TBD", "2026-11-29; pending",
                  "2026-12-01; 아니요", "2026-12-01; 보류", "2026-12-01; maybe", "2026-12-01; unclear",
                  '2026-12-01; decision deferred on "Keep it"', '2026-12-01; decide later on "Keep it"',
                  '2026-12-01; awaiting an answer on "Keep it"', "2026-12-01?"):
        assert checker.confirmed_line(f"- Confirmed: {value}\n") is None


def test_owner_rule_requires_every_cited_ruling_to_be_confirmed(repo):
    (repo / "docs/RULINGS.md").write_text(
        "## R-20261101-1 — confirmed\n- Confirmed: 2026-11-29; in the words\n"
        "## R-20261101-2 — unresolved\n")
    report = checker.Report()
    checker.check_confirmed(repo, report, "docs/CONSTRAINTS.md", [
        (1, 9, ["R-20261101-1", "R-20261101-2"]), (2, 10, ["R-20261101-1"])])
    assert report.items == [
        ("WARN", "rules", "rule 1 (docs/CONSTRAINTS.md:9) cites unconfirmed RULINGS entries: R-20261101-2")]


def test_only_a_yes_dates_a_ruling(repo):
    (repo / "docs/RULINGS.md").write_text(
        "## R-20261101-1 — date after refusal\n- Kind: priority\n- Confirmed: not yet, 2026-11-29\n"
        "## R-20261101-2 — dated refusal\n- Kind: preference\n- Confirmed: 2026-11-29; no, do not make this a rule\n"
        '## R-20261101-3 — quote\n- Kind: priority\n- Confirmed: "yes, keep it" on 2026-11-29\n'
        "## R-20261101-4 — dated yes\n- Kind: preference\n- Confirmed: 2026-11-29; in the words\n"
        '## R-20261101-5 — date in answer\n- Kind: preference\n- Confirmed: 2026-11-04; "Keep 2026-11-29"\n')
    report = checker.Report()
    checker.check_due(repo, report, 7, date(2026, 11, 30))
    [(level, area, message)] = report.items
    assert (level, area) == ("WARN", "due")
    assert "(R-20261101-1, R-20261101-2, R-20261101-5)" in message


def test_claude_md_that_only_imports_agents_md_is_allowed(repo, monkeypatch, capsys):
    (repo / "CLAUDE.md").write_text("@AGENTS.md\n")
    _, out = run_checker(repo, monkeypatch, capsys)
    assert "makes Claude Code read it instead of AGENTS.md" not in out
    (repo / "CLAUDE.md").write_text("@AGENTS.md\nAlso run the tests.\n")
    _, out = run_checker(repo, monkeypatch, capsys)
    assert "makes Claude Code read it instead of AGENTS.md" in out


def test_a_link_to_rulings_is_not_an_attribution(repo, monkeypatch, capsys):
    agents = repo / "AGENTS.md"
    agents.write_text(agents.read_text() + "- Grill Ada about every expired [RULINGS](docs/RULINGS.md) decision.\n"
                      "- Ada wanted the fixtures green.\n")
    _, out = run_checker(repo, monkeypatch, capsys)
    assert "1 line(s) attribute words to Ada" in out


def test_link_to_a_missing_heading_fails(repo, monkeypatch, capsys):
    (repo / "docs/RULINGS.md").write_text("# Rulings\n\n## R-20261201-1 — 2026-12-01 11:48 KST — author list\n\n## Notes\n\n## Notes\n")
    goal = repo / "docs/GOAL.md"
    goal.write_text(goal.read_text() + "\n[short](RULINGS.md#r-20261201-1) · [full](RULINGS.md#r-20261201-1--2026-12-01-1148-kst--author-list)"
                    " · [repeat](RULINGS.md#notes-1) · [self](#target)\n")
    status, output = run_checker(repo, monkeypatch, capsys)
    assert status == 1
    assert "links to missing heading RULINGS.md#r-20261201-1\n" in output + "\n"
    assert output.count("missing heading") == 1


def test_decision_rights_belong_in_constraints(repo):
    (repo / "docs/GOAL.md").write_text("# Goal\n## Target\nx\n## Decision rights\n- Reserved for O: merges.\n")
    (repo / "docs/CONSTRAINTS.md").write_text("# Constraints\n## Hard limits\n## Boundary cases\n")
    report = checker.Report()
    checker.check_sections(repo, report)
    messages = [m for _, _, m in report.items]
    assert any("GOAL.md has a '## Decision rights'" in m for m in messages)
    assert any("CONSTRAINTS.md has no '## Decision rights'" in m for m in messages)


def test_decision_rights_none_is_not_an_untagged_rule(repo):
    (repo / "docs/CONSTRAINTS.md").write_text(
        "# Constraints\n## Hard limits\n1. **A.** [hard] x [external: y]\n## Decision rights\n"
        "- Reserved for O: none beyond the global profile.\n- You may: reboot the box.\n## Boundary cases\n")
    report = checker.Report()
    checker.check_constraints(repo, report, "O", False)
    untagged = [m for _, _, m in report.items if "without a source tag" in m]
    assert len(untagged) == 1 and "reboot the box" in untagged[0]
