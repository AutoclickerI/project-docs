"""Tests for general project-docs scripts (check_docs.py and transcripts.py)."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_docs  # noqa: E402
import transcripts  # noqa: E402


def test_standard_archetype_passes_cleanly_without_research_docs(tmp_path):
    """Tool/library/app repos only need AGENTS.md + docs/PLAN.md (no GOAL/SOTA/FINDINGS ceremony)."""
    (tmp_path / "AGENTS.md").write_text("# AGENTS\nCLI tool. Start at [PLAN](docs/PLAN.md).\n")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "PLAN.md").write_text("# Plan\n## Now\nActive task.\n")
    assert check_docs.check_repo(tmp_path) == []


def test_check_docs_catches_real_defects_and_bloat(tmp_path):
    (tmp_path / "AGENTS.md").write_text(
        "# Agents\nSee [PLAN](docs/PLAN.md), [CONSTRAINTS](docs/CONSTRAINTS.md), [topo](docs/reference/topology.md), /home/alice/local.\n"
    )
    docs = tmp_path / "docs"
    ref = docs / "reference"
    ref.mkdir(parents=True)
    (docs / "GOAL.md").write_text("# Goal\n## G0\nShip fast.\n")
    (docs / "CONSTRAINTS.md").write_text("# Constraints\nExpires: 2020-01-01\n")
    (docs / "PLAN.md").write_text("# Plan\n## Now\nWork [gone](MISSING.md), [tmp](/home/alice/tmp/x.log), [abs-bad](/home/alice/nope.md)\n")
    (docs / "RESOURCES.md").write_text("# Resources\nHost A\n")
    (docs / "RULINGS.md").write_text("# Rulings\nOld.\n")
    (ref / "topology.md").write_text("# Topology\nValid name containing 'log' substring.\n")
    (ref / "archive-plan-20261221.md").write_text("# Archive\n" + ("x\n" * 310))
    issues = check_docs.check_repo(tmp_path)
    msgs = "\n".join(f"{l}: {m}" for l, m in issues)
    assert "ERROR: docs/PLAN.md: broken link (MISSING.md)" in msgs
    assert "ERROR: docs/PLAN.md: ephemeral tmp link (/home/alice/tmp/x.log)" in msgs
    assert "ERROR: docs/PLAN.md: broken link (/home/alice/nope.md)" in msgs
    assert "docs/RESOURCES.md duplicates centralized resource config" in msgs
    assert "docs/RULINGS.md duplicates docs/CONSTRAINTS.md" in msgs
    assert "hardcoded user-home path" in msgs
    assert "expired constraint" in msgs
    assert "archive-plan-20261221.md: archive/log/dated dump filename" in msgs
    assert "archive-plan-20261221.md: unreachable orphan reference doc" in msgs
    assert "archive-plan-20261221.md is 311 lines" in msgs
    # Word-boundary check must NOT falsely flag topology.md
    assert "topology.md: archive/log" not in msgs
    assert "topology.md: unreachable orphan" not in msgs


def test_missing_or_headingless_plan_is_error(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# AGENTS\nRepo.\n")
    assert any(l == "ERROR" and "missing docs/PLAN.md" in m for l, m in check_docs.check_repo(tmp_path))
    (tmp_path / "docs").mkdir()
    assert any(l == "ERROR" and "missing docs/PLAN.md" in m for l, m in check_docs.check_repo(tmp_path))
    for body in ("No h2 heading here.", "## Nowhere", "```md\n## Now\n```\n## Later"):
        (tmp_path / "docs/PLAN.md").write_text(f"# Plan\n{body}\n")
        assert any(l == "ERROR" and "expected 'Now'" in m for l, m in check_docs.check_repo(tmp_path))


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Agents\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/PLAN.md").write_text("## Now\n")
    return tmp_path


def test_present_but_empty_goal_needs_g0(repo):
    (repo / "docs/GOAL.md").touch()
    assert ("ERROR", "docs/GOAL.md has no G0") in check_docs.check_repo(repo)


@pytest.mark.parametrize("state, settled", [
    ("fixed-point active", False), ("**Closed-loop** tuning", False),
    ("non-goal", True), ("**DONE**", True), ("fixed", True), ("closed (merged)", True),
])
def test_plan_state_matches_whole_words(repo, state, settled):
    (repo / "docs/PLAN.md").write_text(f"## Now\n| State |\n| --- |\n| {state} |\n")
    assert any("completed/settled" in m for _, m in check_docs.check_repo(repo)) is settled


def test_reference_links_use_markdown_paths_and_ignore_directories(repo):
    ref = repo / "docs/reference"
    ref.mkdir()
    (ref / "folder.md").mkdir()
    (ref / "user guide.md").write_text("# Guide\n")
    plan = repo / "docs/PLAN.md"
    plan.write_text("## Now\n[guide](reference/user%20guide.md#guide)\n")
    assert check_docs.check_repo(repo) == []
    plan.write_text("## Now\n[guide](docs/reference/user%20guide.md)\n")
    messages = [m for _, m in check_docs.check_repo(repo)]
    assert any("broken link" in m for m in messages)
    assert any("user guide.md: unreachable orphan" in m for m in messages)
    plan.write_text("## Now\n`docs/reference/user guide.md`\n")
    assert check_docs.check_repo(repo) == []


def test_absolute_and_malformed_links_cannot_make_a_reference_reachable(repo):
    ref = repo / "docs/reference"
    ref.mkdir()
    guide = ref / "guide.md"
    guide.write_text("# Guide\n")
    (repo / "docs/PLAN.md").write_text(f"## Now\n[guide]({guide}) [bad](reference/%00.md)\n")
    messages = [m for _, m in check_docs.check_repo(repo)]
    assert any("non-portable absolute link" in m or "ephemeral tmp link" in m for m in messages)
    assert any("broken link (reference/%00.md)" in m for m in messages)
    assert any("guide.md: unreachable orphan" in m for m in messages)


@pytest.fixture
def git(tmp_path):
    def run(*args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *args],
                       cwd=tmp_path, check=True, capture_output=True)
    run("init", "-b", "main")
    return run


def test_ratchet_cli_checks_real_base_and_preserves_unicode_paths(repo, git):
    def cli(*args):
        return subprocess.run([sys.executable, SCRIPTS / "check_docs.py", *args],
                              cwd=repo, capture_output=True, text=True)

    ref = repo / "docs/reference"
    ref.mkdir()
    (repo / "docs/PLAN.md").write_text("## Now\n[guide](reference/étapes.md)\n")
    guide = ref / "étapes.md"
    guide.write_text("x\n" * 301)
    git("add", ".")
    git("commit", "-m", "base")
    git("branch", "baseline")
    assert cli(".", "--git", "--ratchet").returncode == 0
    missing = cli(".", "--ratchet=missing")
    assert missing.returncode == 1 and "cannot read Git baseline" in missing.stdout

    guide.write_text("x\n" * 302)
    for args, base in [
        (("--git", "--ratchet", "."), "HEAD"),
        ((".", "--git", "--ratchet=baseline"), "baseline"),
        (("--git", "--ratchet", "baseline", "."), "baseline"),
    ]:
        result = cli(*args)
        assert result.returncode == 1, result.stderr
        assert "merged branch(es)" in result.stdout
        assert f"ratchet({base}): docs/reference/étapes.md grew 301 -> 302" in result.stdout


def test_independent_ratchet_catches_file_count_and_per_file_growth_even_if_total_shrinks(tmp_path, git):
    """Regression for arithmetic counterexample: 1800 -> 1799 total lines while file count 12 -> 13 and max 150 -> 350."""
    (tmp_path / "AGENTS.md").write_text("# AGENTS\nStart at [PLAN](docs/PLAN.md).\n")
    ref = tmp_path / "docs/reference"
    ref.mkdir(parents=True)
    links = " ".join(f"[f{i}](reference/f{i}.md)" for i in range(12))
    (tmp_path / "docs/PLAN.md").write_text(f"# Plan\n## Now\n{links}\n")
    for i in range(12):
        (ref / f"f{i}.md").write_text("line\n" * 150)
    git("add", "-A")
    git("commit", "-m", "base")

    # Shrink total 1800 -> 1799 while violating BOTH file count (13 > 12) and per-file cap (f0 = 350 > 300)
    (ref / "f0.md").write_text("line\n" * 350)
    for i in range(1, 12):
        (ref / f"f{i}.md").write_text("line\n" * 120)
    (ref / "f12.md").write_text("line\n" * 129)
    (tmp_path / "docs/PLAN.md").write_text(f"# Plan\n## Now\n{links} [f12](reference/f12.md)\n")
    issues = check_docs.check_repo(tmp_path, ratchet_base="HEAD")
    errs = [m for l, m in issues if l == "ERROR"]
    assert any("file count grew 12 -> 13" in m for m in errs)
    assert any("docs/reference/f0.md grew 150 -> 350" in m for m in errs)


def test_transcripts_owner_records_claude_codex_agy(tmp_path):
    cl = tmp_path / "claude.jsonl"
    cl.write_text("\n".join([
        json.dumps({"type": "user", "origin": {"kind": "human"}, "timestamp": "2026-12-06T01:00:00Z", "message": {"content": "hello claude"}}),
        json.dumps({"type": "user", "isMeta": True, "origin": {"kind": "human"}, "timestamp": "2026-12-06T01:01:00Z", "message": {"content": "skip meta"}}),
    ]) + "\n")
    assert [t for _, _, t in transcripts.owner_records(cl)] == ["hello claude"]

    agy = tmp_path / "agy.jsonl"
    agy.write_text(json.dumps({"source": "USER_EXPLICIT", "type": "USER_INPUT", "created_at": "2026-12-06T02:00:00Z",
                               "content": "<USER_REQUEST>\nhello agy\n</USER_REQUEST>\n<ADDITIONAL_METADATA>x"}) + "\n")
    assert [t for _, _, t in transcripts.owner_records(agy)] == ["hello agy"]

    cx = tmp_path / "codex.jsonl"
    cx.write_text("\n".join([
        json.dumps({"type": "session_meta", "payload": {"cwd": "/repo", "originator": "codex_cli"}}),
        json.dumps({"type": "response_item", "timestamp": "2026-12-06T03:00:00Z",
                    "payload": {"type": "message", "role": "user",
                                "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.text"]},
                                "content": [{"text": "hello codex"}]}}),
    ]) + "\n")
    recs = list(transcripts.owner_records(cx))
    assert len(recs) == 1 and recs[0][2] == "hello codex" and recs[0][1]["cwd"] == "/repo"


def test_transcript_reports_bad_candidate_numbers_and_keeps_reading(tmp_path):
    capture = tmp_path / "events.jsonl"
    row = {"type": "user", "origin": {"kind": "human"}, "message": {"content": "ok"}}
    capture.write_text('{"kind": "human", bad}\n{"truncated":\n{}\n' + json.dumps(row) + '\n')
    errors = []
    output = list(transcripts.owner_records(capture, on_malformed=errors.append))
    assert [text for _, _, text in output] == ["ok"]
    assert errors == [1, 2]
    assert list(transcripts.owner_records(capture)) == output
