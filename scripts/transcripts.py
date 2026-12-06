"""Read owner-authored messages from Claude Code, Codex, and Antigravity (agy) JSONL transcripts."""
import json
from pathlib import Path
import re

AGENT_DRIVERS = ("claude", "codex_exec")
INBOX_TURN = "<system-reminder>\n[agent-hooks inbox"
AGY_REQ = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
AGY_META = re.compile(r"\s*<ADDITIONAL_METADATA>.*", re.S)


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in ("text", "input_text"))
    return ""


def owner_text(rec):
    t = rec.get("type")
    if t == "attachment":
        att = rec.get("attachment") or {}
        if att.get("type") == "queued_command" and (att.get("origin") or {}).get("kind") == "human":
            return _text(att.get("prompt"))
    elif t == "user":
        if rec.get("isSidechain") or rec.get("isMeta") or rec.get("isCompactSummary"):
            return None
        res = rec.get("toolUseResult")
        if isinstance(res, dict) and isinstance(res.get("answers"), dict) and res["answers"]:
            notes = res.get("annotations") or {}
            return "(question-tool answers) " + "\n".join(
                f'Q: "{q}" A: "{a}"' + (f' Note: "{n}"' if (n := (notes.get(q) or {}).get("notes") if isinstance(notes.get(q), dict) else None) else "")
                for q, a in res["answers"].items()
            )
        if (rec.get("origin") or {}).get("kind") == "human":
            return _text((rec.get("message") or {}).get("content"))
    elif t == "response_item":
        pl = rec.get("payload") or {}
        if pl.get("type") == "message" and pl.get("role") == "user":
            kinds = (pl.get("internal_chat_message_metadata_passthrough") or {}).get("content_item_kinds") or []
            txt = "\n".join(it["text"] for it, k in zip(pl.get("content") or [], kinds) if str(k).startswith("user.") and isinstance(it, dict) and "text" in it)
            return None if txt.startswith(INBOX_TURN) else txt
    elif rec.get("source") == "USER_EXPLICIT" and t == "USER_INPUT" and isinstance(raw := rec.get("content"), str):
        m = AGY_REQ.search(raw)
        return (m.group(1) if m else AGY_META.sub("", raw)).strip() or None
    return None


def owner_records(transcript_path):
    path, cwd = Path(transcript_path or ""), None
    if not path.is_file():
        return
    with open(path, encoding="utf-8", errors="replace") as fh:
        for no, line in enumerate(fh, 1):
            if no == 1 and '"session_meta"' in line:
                pl = json.loads(line)["payload"]
                if isinstance(pl.get("source"), dict) or any(d in str(pl.get("originator", "")).lower() for d in AGENT_DRIVERS):
                    return
                cwd = pl.get("cwd") or cwd
            if '"turn_context"' in line:
                try:
                    rec = json.loads(line)
                    if rec.get("type") == "turn_context":
                        cwd = rec["payload"].get("cwd", cwd); continue
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            if not any(k in line for k in ('"human"', '"answers"', '"user.', '"USER_EXPLICIT"')):
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if (txt := owner_text(rec)) and txt.strip():
                rec.setdefault("timestamp", rec.get("created_at", ""))
                if cwd is not None:
                    rec.setdefault("cwd", cwd)
                yield no, rec, txt
