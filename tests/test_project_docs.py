"""Tests for lean project-docs scripts (check_docs.py and transcripts.py)."""
import datetime as dt
import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_docs  # noqa: E402
import transcripts  # noqa: E402


def test_check_docs_catches_real_defects(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Agents\nSee [PLAN](docs/PLAN.md), [CONSTRAINTS](docs/CONSTRAINTS.md), [RESOURCES](docs/RESOURCES.md).\n")
    docs = tmp_path / "docs"
    docs.mkdir()
    for name in check_docs.OWNER_DOCS:
        (docs / name).write_text(f"# {name}\n")
    (docs / "GOAL.md").write_text("# Goal\n## G0\nShip fast.\n")
    (docs / "PLAN.md").write_text("# Plan\n## Now\nWork [R-20261206-99](RULINGS.md)\n")
    (docs / "RULINGS.md").write_text("# Rulings\n## R-20261101-1\n- Kind: preference\n- Confirmed: 2026-11-01\n")
    (docs / "RESOURCES.md").write_text("# Resources\n50 GB free\n")
    issues = check_docs.check_repo(tmp_path, today=dt.date(2026, 12, 6))
    msgs = "\n".join(m for _, m in issues)
    assert "dangling ruling ID R-20261206-99" in msgs
    assert "R-20261101-1 (preference) due" in msgs
    assert "live capacity numbers" in msgs
    (docs / "RESOURCES.md").write_text("# Resources\n\n## Live inventory\nHost A\n")
    assert any("live capacity numbers" in m for _, m in check_docs.check_repo(tmp_path, today=dt.date(2026, 12, 6)))
    (docs / "PLAN.md").write_text(
        "# Plan\n## Now\nActive.\n\n| Id | Work | State |\n|---|---|---|\n"
        "| A | Done work | merged |\n| B | Parked work | parked |\n| C | Diary | " + ("x" * 650) + " |\n"
    )
    plan_msgs = "\n".join(m for _, m in check_docs.check_repo(tmp_path, today=dt.date(2026, 12, 6)))
    assert "1 completed/settled row(s)" in plan_msgs and "1 oversized table row(s)" in plan_msgs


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
