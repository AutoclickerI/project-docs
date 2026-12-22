"""Tests for general project-docs scripts (check_docs.py and transcripts.py)."""
import json
from pathlib import Path
import sys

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


def test_check_docs_catches_real_defects(tmp_path):
    (tmp_path / "AGENTS.md").write_text(
        "# Agents\nSee [PLAN](docs/PLAN.md), [CONSTRAINTS](docs/CONSTRAINTS.md), /home/alice/local.\n"
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "GOAL.md").write_text("# Goal\n## G0\nShip fast.\n")
    (docs / "CONSTRAINTS.md").write_text("# Constraints\nExpires: 2020-01-01\n")
    (docs / "PLAN.md").write_text("# Plan\n## Now\nWork [gone](MISSING.md)\n")
    (docs / "RESOURCES.md").write_text("# Resources\nHost A\n")
    (docs / "RULINGS.md").write_text("# Rulings\nOld.\n")
    issues = check_docs.check_repo(tmp_path)
    msgs = "\n".join(m for _, m in issues)
    assert "broken link (MISSING.md)" in msgs
    assert "docs/RESOURCES.md duplicates centralized resource config" in msgs
    assert "docs/RULINGS.md duplicates docs/CONSTRAINTS.md" in msgs
    assert "hardcoded user-home path" in msgs
    assert "expired constraint" in msgs
    (docs / "RESOURCES.md").unlink()
    (docs / "RULINGS.md").unlink()
    (docs / "PLAN.md").write_text(
        "# Plan\n## Now\nActive.\n\n| Id | Work | State |\n|---|---|---|\n"
        "| A | Done work | merged |\n| B | Parked work | parked |\n"
    )
    plan_msgs = "\n".join(m for _, m in check_docs.check_repo(tmp_path))
    assert "1 completed/settled row(s)" in plan_msgs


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
