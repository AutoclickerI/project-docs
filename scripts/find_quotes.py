#!/usr/bin/env python3
"""Find the owner's own messages in Claude Code, Codex and Hermes transcripts.

Prints each human-typed message, and each answer the owner chose in a question tool, that matches PATTERN
(a regex, case-insensitive by default) with its local time, tool and project, so a ruling can be quoted
verbatim. Question-tool records retain the agent's question separately from the owner's answer and
notes; a match in a question is not attributed to the owner. Claude Code and Codex authorship comes from
transcripts.owner_records, which lens refresh and review triage also use: it reads each record's structure and
skips Codex sessions that Claude Code or codex exec drive. Codex .jsonl.zst archives are streamed with zstd;
their source receipts name the archive and decompressed line. Distinct source files are retained even if an
archive and plain rollout share a name. A Codex message's project is the working directory of its turn. Transcript
files are scanned in parallel (--jobs). Hermes keeps top-level interactive sessions and skips injected notices.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

# The skill is symlinked from ~/.claude/skills and ~/.agents/skills; the resolved path is the harness repo.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcripts import (answered_questions, answers_text, owner_records, question_answers,  # noqa: E402
                         utc_instant)

HERMES_SOURCES = ("tui", "telegram", "local", "cli")       # sessions the owner types into
OUT_OF_BAND = re.compile(r"^\[OUT-OF-BAND USER MESSAGE[^\]]*\]\s*(.*?)\s*\[/OUT-OF-BAND USER MESSAGE\]\s*$", re.S)
CODEX_REPLY = re.compile(r"<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>", re.S)
FIELDS = ("timestamp", "client", "project", "text", "source")


def local_time(ts):
    return utc_instant(ts).astimezone().strftime("%Y-%m-%d %H:%M %Z")


def before_since(ts, since):
    return bool(since and utc_instant(ts).date().isoformat() < since)


def codex_question_answers(text, source):
    """Question/answer pairs of a Codex question-tool reply, or None for other owner text. Codex records the reply
    as user.text, a JSON list of the agent's questions with the owner's answers in a wrapper element; an
    unreadable reply is an error, since reading it as plain text would attribute the agent's questions to the
    owner."""
    if not text.lstrip().startswith("<send_user_message_question_reply"):
        return None
    m = CODEX_REPLY.fullmatch(text.strip())
    try:
        items = json.loads(m.group(1)) if m else None
    except json.JSONDecodeError:
        items = None
    if not (isinstance(items, list) and items and all(
            isinstance(item, dict) and isinstance(item.get("question"), str) and isinstance(item.get("answer"), str)
            for item in items)):
        raise ValueError(f"unreadable Codex question-tool reply at {source}")
    return [dict(agent_question=item["question"], owner_answer=item["answer"]) for item in items]


def answer_matches(pairs, rx):
    """First regex hit in each component; coordinates refer to that component's exact text."""
    matches = []
    for index, pair in enumerate(pairs):
        for field in ("agent_question", "owner_answer", "owner_note"):
            value = pair.get(field)
            hit = rx.search(value) if isinstance(value, str) else None
            if hit:
                matches.append(dict(question_index=index, field=field, start=hit.start(), end=hit.end()))
    return matches


def answer_match_summary(locations):
    fields = {hit["field"] for hit in locations}
    if fields == {"agent_question"}:
        return "Match only in agent-written question; no match in the owner's answer or note."
    names = {"agent_question": "agent-written question", "owner_answer": "owner answer/selection",
             "owner_note": "owner note"}
    return "Match in: " + ", ".join(names[field] for field in names if field in fields) + "." if fields else (
        "Match spans the rendered question/answer formatting; no component matches separately.")


def claude_paths(root):
    return sorted(root.glob("*/*.jsonl"))


def codex_paths(root):
    return sorted([*root.glob("**/rollout-*.jsonl"), *root.glob("**/rollout-*.jsonl.zst")])


def claude_messages(root, project, since):
    for path in claude_paths(root):
        yield from claude_file(path, project, since)


def codex_messages(root, project, since):
    for path in codex_paths(root):
        yield from codex_file(path, project, since)


def claude_file(path, project, since):
    dir_match = project is None or project.lower() in path.parent.name.lower()
    for no, rec, text in owner_records(path):
        ts = rec.get("timestamp", "")
        if before_since(ts, since):
            continue
        if project and not dir_match and project.lower() not in str(rec.get("cwd", "")).lower():
            continue
        record = dict(timestamp=ts, client="claude", project=rec.get("cwd") or path.parent.name,
                      text=text, source=f"{path}:{no}")
        # Preserve recorded session context as evidence, without changing owner_records selection.
        if "sessionKind" in rec:
            record["source_provenance"] = {"sessionKind": rec["sessionKind"]}
        answered = answered_questions(rec)
        if answered is not None:
            record["question_answers"] = question_answers(answered)
        yield record


def codex_file(path, project, since):
    for no, rec, text in owner_records(path):       # none in a session another agent drives
        # A subagent thread opens with copies of its parent's messages, stamped with the fork time.
        if (rec.get("metadata") or {}).get("inherited_user_message"):
            continue
        ts = rec.get("timestamp", "")
        if before_since(ts, since):
            continue
        if project and project.lower() not in str(rec.get("cwd", "")).lower():
            continue
        record = dict(timestamp=ts, client="codex", project=rec.get("cwd", path.name), text=text,
                      source=f"{path}:{no}")
        pairs = codex_question_answers(text, record["source"])
        if pairs is not None:
            record["question_answers"] = pairs
            record["text"] = answers_text(pairs)
        yield record


@lru_cache(maxsize=None)
def compiled(pattern, flags):
    return re.compile(pattern, flags)


def matching(records, rx):
    """The records whose text matches, each with where the match falls if it answers a question tool."""
    for record in records:
        if rx.search(record["text"]):
            if "question_answers" in record:
                record["match_locations"] = answer_matches(record["question_answers"], rx)
            yield record


def file_hits(task):
    reader, path, project, since, pattern, flags = task
    return list(matching(READERS[reader](Path(path), project, since), compiled(pattern, flags)))


READERS = dict(claude=claude_file, codex=codex_file)


def hermes_messages(db_path, project, since):
    """Owner messages in Hermes: user rows of top-level interactive sessions, one per text per session
    (compaction re-inserts copies), with out-of-band messages unwrapped and injected notices skipped."""
    if not Path(db_path).is_file():
        return
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    since_ts = datetime.fromisoformat(since).replace(tzinfo=timezone.utc).timestamp() if since else 0
    marks = ",".join("?" * len(HERMES_SOURCES))
    rows = db.execute(
        f"""SELECT timestamp, source, cwd, content, session_id, id FROM (
                SELECT m.timestamp, s.source, s.cwd, m.content, m.session_id, m.id,
                       ROW_NUMBER() OVER (PARTITION BY m.session_id, m.content ORDER BY m.timestamp, m.id) AS rn
                FROM sessions s JOIN messages m ON m.session_id = s.id
                WHERE s.parent_session_id IS NULL AND s.source IN ({marks}) AND m.role = 'user'
                  AND m._compressed_summary = 0 AND m.timestamp >= ?
            ) WHERE rn = 1""", (*HERMES_SOURCES, since_ts))
    for ts, source, cwd, text, sid, mid in rows:
        text = text or ""
        m = OUT_OF_BAND.match(text)
        if m:
            text = m.group(1)
        elif text.lstrip().startswith(("[", "<")):
            continue
        if project and project.lower() not in str(cwd or "").lower():
            continue
        if text.strip():
            yield dict(timestamp=datetime.fromtimestamp(ts).astimezone().isoformat(), client=f"hermes/{source}",
                       project=cwd or "?", text=text, source=f"{db_path} session {sid} message {mid}")
    db.close()


def excerpt(text, m, width):
    flat = " ".join(text.split())
    if len(flat) <= 2 * width:
        return flat
    hit = re.search(m.re.pattern, flat, m.re.flags)
    start = max(0, (hit.start() if hit else 0) - width)
    return ("…" if start else "") + flat[start:start + 2 * width] + "…"


def main():
    ap = argparse.ArgumentParser(description="Find the owner's own messages in Claude Code, Codex and Hermes transcripts.")
    ap.add_argument("pattern", help="regex to search for in the owner's messages")
    ap.add_argument("--project", help="substring of the project path (session dir or cwd)")
    ap.add_argument("--since", help="YYYY-MM-DD (UTC date of the message)")
    ap.add_argument("--max", type=int, default=0, help="maximum matches to print (default 0: all)")
    ap.add_argument("--width", type=int, default=300, help="excerpt half-width in characters")
    ap.add_argument("--format", choices=("text", "jsonl"), default="text",
                    help="text excerpts or full JSON records with exact timestamps and source receipts")
    ap.add_argument("--case", action="store_true", help="case-sensitive match")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1), help="parallel file readers")
    ap.add_argument("--claude-root", default=str(Path.home() / ".claude/projects"))
    ap.add_argument("--codex-root", default=str(Path.home() / ".codex/sessions"))
    ap.add_argument("--hermes-db", default=str(Path.home() / ".hermes/state.db"))
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--no-codex", action="store_true")
    ap.add_argument("--no-hermes", action="store_true")
    args = ap.parse_args()
    if args.max < 0 or args.jobs < 1:
        ap.error("--max must be nonnegative and --jobs positive")

    flags = 0 if args.case else re.IGNORECASE
    rx = compiled(args.pattern, flags)
    paths = []
    if not args.no_claude:
        paths += [("claude", path) for path in claude_paths(Path(args.claude_root))]
    if not args.no_codex:
        paths += [("codex", path) for path in codex_paths(Path(args.codex_root))]
    searched = [f"{sum(r == reader for r, _ in paths)} {reader.capitalize()} transcript(s)"
                for reader in ("claude", "codex") if not getattr(args, f"no_{reader}")]
    missing = [root for flag, root in ((args.no_claude, args.claude_root), (args.no_codex, args.codex_root),
                                       (args.no_hermes, args.hermes_db)) if not flag and not Path(root).exists()]
    if not args.no_hermes and Path(args.hermes_db).is_file():
        searched.append("Hermes")
    paths.sort(key=lambda task: -task[1].stat().st_size)        # largest first balances the workers
    tasks = [(reader, str(path), args.project, args.since, args.pattern, flags) for reader, path in paths]
    hits = []
    if args.jobs == 1:
        for task in tasks:
            hits += file_hits(task)
    else:
        with ProcessPoolExecutor(args.jobs) as pool:
            for found in pool.map(file_hits, tasks):
                hits += found
    if not args.no_hermes:
        hits += matching(hermes_messages(args.hermes_db, args.project, args.since), rx)

    hits.sort(key=lambda record: (utc_instant(record["timestamp"]), tuple(record[field] for field in FIELDS)))
    for record in hits[-args.max:] if args.max else hits:
        if args.format == "jsonl":
            print(json.dumps(record, ensure_ascii=False))
        else:
            ts, tool, where, text, origin = (record[field] for field in FIELDS)
            ex = excerpt(text, rx.search(text), args.width)
            provenance = ("  " + answer_match_summary(record["match_locations"]) + "\n"
                          if "match_locations" in record else "")
            if "source_provenance" in record:
                provenance += ("  recorded sessionKind: " +
                               json.dumps(record["source_provenance"]["sessionKind"], ensure_ascii=False) + "\n")
            print(f"{local_time(ts)}  {tool}  {where}\n  {ex}\n{provenance}  source: {origin}\n")
    limited = args.max and len(hits) > args.max
    print(f"{len(hits)} match(es){f', last {args.max} shown' if limited else ''} in {', '.join(searched) or 'nothing'}"
          + (f"; not found, so not searched: {', '.join(missing)}" if missing else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
