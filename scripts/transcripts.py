"""Read owner-authored messages from Claude Code, Codex, and Antigravity (agy) JSONL transcripts."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess

AGENT_DRIVERS = ("claude", "codex_exec")
INBOX_TURN = "<system-reminder>\n[agent-hooks inbox"
AGY_REQ = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
AGY_META = re.compile(r"\s*<ADDITIONAL_METADATA>.*", re.S)
AGY_URI = re.compile(rb"file://(/[A-Za-z0-9._/~+-]+)")


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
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
            lines = [f'Q: "{q}" A: "{a}"' + (f' Note: "{n}"' if (n := (notes.get(q) or {}).get("notes") if isinstance(notes.get(q), dict) else None) else "")
                     for q, a in res["answers"].items()]
            return "(question-tool answers) " + "\n".join(lines)
        if (rec.get("origin") or {}).get("kind") == "human":
            return _text((rec.get("message") or {}).get("content"))
    elif t == "response_item":
        pl = rec.get("payload") or {}
        if pl.get("type") == "message" and pl.get("role") == "user":
            kinds = (pl.get("internal_chat_message_metadata_passthrough") or {}).get("content_item_kinds") or []
            txt = "\n".join(it["text"] for it, k in zip(pl.get("content") or [], kinds) if str(k).startswith("user.") and isinstance(it, dict) and "text" in it)
            return None if txt.startswith(INBOX_TURN) else txt
    elif rec.get("source") == "USER_EXPLICIT" and t == "USER_INPUT":
        raw = rec.get("content")
        if isinstance(raw, str):
            m = AGY_REQ.search(raw)
            return (m.group(1) if m else AGY_META.sub("", raw)).strip() or None
    return None


def agy_workspace(transcript_path):
    p = Path(transcript_path)
    if len(p.parts) < 4 or p.parts[-3:] != (".system_generated", "logs", "transcript.jsonl"):
        return None
    db = p.parents[4] / "conversations" / f"{p.parts[-4]}.db"
    if not db.is_file():
        return None
    try:
        with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as con:
            row = con.execute("SELECT data FROM trajectory_metadata_blob LIMIT 1").fetchone()
        if row and isinstance(row[0], (bytes, bytearray)):
            blob = bytes(row[0])
            idx = blob.find(b"file:///")
            if idx >= 1 and 8 <= blob[idx - 1] <= 512 and idx + blob[idx - 1] <= len(blob):
                cand = blob[idx:idx + blob[idx - 1]].decode("utf-8", "ignore")
                if cand.startswith("file:///") and all(ord(c) >= 0x20 for c in cand):
                    return cand[7:]
            if idx >= 0 and (m := AGY_URI.match(blob, idx)):
                return m.group(1).decode("utf-8", "ignore")
    except (sqlite3.Error, OSError):
        pass
    return None


def transcript_lines(path):
    p = Path(path)
    if p.suffix != ".zst":
        with open(p, encoding="utf-8", errors="replace") as fh:
            yield from fh
        return
    with subprocess.Popen(["zstd", "-q", "-d", "-c", "--", str(p)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace") as dec:
        try:
            yield from dec.stdout
            err = dec.stderr.read().strip()
            if dec.wait():
                raise ValueError(f"cannot decompress {p}: {err}")
        finally:
            if dec.poll() is None:
                dec.terminate()


def owner_records(transcript_path):
    path = Path(transcript_path or "")
    if not path.is_file():
        return
    cwd = agy_workspace(path)
    with closing(transcript_lines(path)) as fh:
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
                        cwd = rec["payload"].get("cwd", cwd)
                        continue
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            if '"human"' not in line and '"answers"' not in line and '"user.' not in line and '"USER_EXPLICIT"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            txt = owner_text(rec)
            if txt and txt.strip():
                if not rec.get("timestamp") and rec.get("created_at"):
                    rec["timestamp"] = rec["created_at"]
                if cwd is not None:
                    rec.setdefault("cwd", cwd)
                yield no, rec, txt
