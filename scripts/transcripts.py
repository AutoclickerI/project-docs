"""Read owner-authored messages from Claude Code, Codex, Antigravity (agy) JSONL transcripts, and Hermes SQLite DBs."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

AGENT_DRIVERS = ("claude", "codex_exec")
INBOX_TURN = "<system-reminder>\n[agent-hooks inbox"
AGY_REQ = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
AGY_META = re.compile(r"\s*<ADDITIONAL_METADATA>.*", re.S)
HERMES_HUMAN_DISPLAY_KINDS = ("", "steer")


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


def _hermes_content_text(raw):
    if not isinstance(raw, str):
        return _text(raw)
    s = raw.strip()
    if s.startswith("["):
        try:
            parsed = json.loads(s)
        except ValueError:
            return raw
        if isinstance(parsed, list):
            return _text(parsed)
    return raw


def _hermes_records(db_path, cwd_prefix=None, session_id=None):
    uri = f"file:{db_path.resolve()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"sessions", "messages"} <= tables:
            return
        mcols = {r[1] for r in conn.execute("PRAGMA table_info(messages)")}
        scols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
        conds = ["m.role = 'user'"]
        params = []
        if "parent_session_id" in scols:
            conds.append("s.parent_session_id IS NULL")
        if "_compressed_summary" in mcols:
            conds.append("COALESCE(m._compressed_summary, 0) = 0")
        if "display_kind" in mcols:
            ph = ",".join("?" for _ in HERMES_HUMAN_DISPLAY_KINDS)
            conds.append(f"(m.display_kind IS NULL OR m.display_kind IN ({ph}))")
            params.extend(HERMES_HUMAN_DISPLAY_KINDS)
        if session_id:
            conds.append("m.session_id = ?")
            params.append(session_id)
        if cwd_prefix and "cwd" in scols:
            conds.append("(s.cwd = ? OR s.cwd LIKE ?)")
            base = str(cwd_prefix).rstrip("/")
            params.extend([base, base + "/%"])
        cwd_expr = "s.cwd" if "cwd" in scols else "NULL"
        src_expr = "s.source" if "source" in scols else "'hermes'"
        dk_expr = "m.display_kind" if "display_kind" in mcols else "NULL"
        q = (
            f"SELECT m.id, m.session_id, m.timestamp, {cwd_expr}, {src_expr}, {dk_expr}, m.content "
            f"FROM messages m JOIN sessions s ON m.session_id = s.id "
            f"WHERE {' AND '.join(conds)} ORDER BY m.id"
        )
        for mid, sid, ts, cwd, source, dkind, content in conn.execute(q, params):
            txt = _hermes_content_text(content)
            if not txt or not txt.strip():
                continue
            iso_ts = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if isinstance(ts, (int, float)) else (ts or "")
            rec = {"type": "hermes_user", "session_id": sid, "source": source, "timestamp": iso_ts, "display_kind": dkind or ""}
            if cwd:
                rec["cwd"] = cwd
            yield mid, rec, txt
    finally:
        conn.close()


def owner_records(transcript_path, *, cwd_prefix=None, session_id=None, on_malformed=None):
    """Yield human input. Optionally report line numbers of malformed candidate or truncated records."""
    path, cwd = Path(transcript_path or ""), None
    if not path.is_file():
        return
    if path.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
        yield from _hermes_records(path, cwd_prefix=cwd_prefix, session_id=session_id)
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
            candidate = any(k in line for k in ('"human"', '"answers"', '"user.', '"USER_EXPLICIT"'))
            if not candidate and (on_malformed is None or line.rstrip().endswith("}") or not line.strip()):
                continue
            try:
                rec = json.loads(line)
            except (ValueError, RecursionError):
                if on_malformed is not None:
                    on_malformed(no)
                continue
            if not isinstance(rec, dict):
                if on_malformed is not None:
                    on_malformed(no)
                continue
            if not candidate:
                continue
            if (txt := owner_text(rec)) and txt.strip():
                rec.setdefault("timestamp", rec.get("created_at", ""))
                if cwd is not None:
                    rec.setdefault("cwd", cwd)
                if cwd_prefix and (rec_cwd := rec.get("cwd")):
                    base = str(cwd_prefix).rstrip("/")
                    if rec_cwd != base and not rec_cwd.startswith(base + "/"):
                        continue
                yield no, rec, txt
