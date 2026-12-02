#!/usr/bin/env python3
"""Find the owner's own messages in Claude Code, Codex and Hermes transcripts.

Prints each human-typed message, and each answer the owner chose in a question tool, that matches PATTERN
(a regex, case-insensitive by default) with its local time, tool and project, so a ruling can be quoted
verbatim. Question-tool records retain the agent's question separately from the owner's answer and
notes; a match in a question is not attributed to the owner. Claude Code and Codex authorship comes from
transcripts.owner_records, which lens refresh and review triage also use: it reads each record's structure and
skips Codex sessions that Claude Code or codex exec drive. Codex .jsonl.zst archives are streamed with zstd;
their source receipts name the archive and decompressed line. Distinct source files are retained even if an
archive and plain rollout share a name. A Codex message's project is the working directory of its turn. Hermes
keeps top-level interactive sessions and skips injected notices.

Unfiltered owner records are cached in $XDG_CACHE_HOME/project-docs/owner-messages.sqlite (default
~/.cache/project-docs/owner-messages.sqlite, override with --cache). The cache is private, derived data
and safe to delete. New and changed transcript files are read in parallel (--jobs).
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path

# The skill is symlinked from ~/.claude/skills and ~/.agents/skills; the resolved path is the harness repo.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcripts import (answered_questions, answers_text, owner_records, question_answers,  # noqa: E402
                         utc_instant)

HERMES_SOURCES = ("tui", "telegram", "local", "cli")       # sessions the owner types into
OUT_OF_BAND = re.compile(r"^\[OUT-OF-BAND USER MESSAGE[^\]]*\]\s*(.*?)\s*\[/OUT-OF-BAND USER MESSAGE\]\s*$", re.S)
CODEX_REPLY = re.compile(r"<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>", re.S)
FIELDS = ("timestamp", "client", "project", "text", "source")
CACHE_VERSION = 2
CACHE_APP_ID = 0x50445143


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


def claude_file(path):
    for no, rec, text in owner_records(path):
        record = dict(timestamp=rec.get("timestamp", ""), client="claude", project=rec.get("cwd") or path.parent.name,
                      text=text, source=f"{path}:{no}")
        # Preserve recorded session context as evidence, without changing owner_records selection.
        if "sessionKind" in rec:
            record["source_provenance"] = {"sessionKind": rec["sessionKind"]}
        answered = answered_questions(rec)
        if answered is not None:
            record["question_answers"] = question_answers(answered)
        yield str(rec.get("cwd", "")), record


def codex_file(path):
    for no, rec, text in owner_records(path):       # none in a session another agent drives
        # A subagent thread opens with copies of its parent's messages, stamped with the fork time.
        if (rec.get("metadata") or {}).get("inherited_user_message"):
            continue
        record = dict(timestamp=rec.get("timestamp", ""), client="codex", project=rec.get("cwd", path.name), text=text,
                      source=f"{path}:{no}")
        pairs = codex_question_answers(text, record["source"])
        if pairs is not None:
            record["question_answers"] = pairs
            record["text"] = answers_text(pairs)
        yield str(rec.get("cwd", "")), record


READERS = dict(claude=claude_file, codex=codex_file)


def hermes_session(db, sid, source, cwd):
    seen = set()
    for mid, ts, text in db.execute(
            """SELECT id, timestamp, content FROM messages
               WHERE session_id = ? AND role = 'user' AND _compressed_summary = 0
               ORDER BY timestamp, id""", (sid,)):
        if not text or text in seen:
            continue
        # Compaction re-inserts copies. Keep the first raw text before unwrapping or applying a date filter.
        seen.add(text)
        m = OUT_OF_BAND.match(text)
        if m:
            text = m.group(1)
        elif text.lstrip().startswith(("[", "<")):
            continue
        if text.strip():
            yield str(cwd or ""), dict(timestamp=ts, client=f"hermes/{source}", project=cwd or "?",
                                       text=text, source=f"session {sid} message {mid}")


def init_cache(db):
    app_id, = db.execute("PRAGMA application_id").fetchone()
    version, = db.execute("PRAGMA user_version").fetchone()
    if app_id == CACHE_APP_ID and version == CACHE_VERSION:
        return
    if app_id != CACHE_APP_ID and db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
        raise ValueError("--cache must name an owner-message cache or a new file")
    # Keep the rebuild in the caller's transaction, including the version change.
    db.execute("DROP TABLE IF EXISTS records")
    db.execute("DROP TABLE IF EXISTS inputs")
    db.execute("""CREATE TABLE inputs (
                    id INTEGER PRIMARY KEY, client TEXT, root TEXT, name TEXT, stamp TEXT,
                    UNIQUE (client, root, name))""")
    db.execute("""CREATE TABLE records (
                    input INTEGER REFERENCES inputs(id) ON DELETE CASCADE,
                    timestamp, cwd TEXT, text TEXT, metadata TEXT)""")
    db.execute("CREATE INDEX records_input ON records(input)")
    db.execute(f"PRAGMA application_id = {CACHE_APP_ID}")
    db.execute(f"PRAGMA user_version = {CACHE_VERSION}")


def changed_inputs(db, client, root, stamps):
    previous = {name: json.loads(stamp) for name, stamp in db.execute(
        "SELECT name, stamp FROM inputs WHERE client = ? AND root = ?", (client, root))}
    db.executemany("DELETE FROM inputs WHERE client = ? AND root = ? AND name = ?",
                   ((client, root, name) for name in previous.keys() - stamps.keys()))
    return [name for name, stamp in stamps.items() if previous.get(name) != stamp]


def cache_row(cwd, record):
    order = record["timestamp"]
    text = record["text"]
    record["text"] = ""  # Keep JSONL field order while storing searchable text separately.
    return order, cwd.lower(), text, json.dumps(record, ensure_ascii=False)


def save_input(db, client, root, name, stamp, rows):
    input_id = db.execute("INSERT OR REPLACE INTO inputs (client, root, name, stamp) VALUES (?, ?, ?, ?)",
                          (client, root, name, json.dumps(stamp))).lastrowid
    db.executemany("INSERT INTO records VALUES (?, ?, ?, ?, ?)", ((input_id, *row) for row in rows))


def read_file(task):
    client, path = task
    try:
        return [cache_row(cwd, record) for cwd, record in READERS[client](Path(path))]
    except FileNotFoundError:
        if Path(path).exists():
            raise
        return []


def refresh_inputs(db, roots, files, jobs):
    tasks = []
    for client, stamps in files.items():
        tasks.extend((client, name) for name in changed_inputs(db, client, roots[client], stamps))
    tasks.sort(key=lambda task: -files[task[0]][task[1]][0])

    with (ProcessPoolExecutor(min(jobs, len(tasks))) if jobs > 1 and tasks else nullcontext()) as pool:
        results = pool.map(read_file, tasks) if pool else map(read_file, tasks)
        # File readers can work while the main process refreshes the read-only Hermes snapshot.
        hermes_found = "hermes" in roots and refresh_hermes(db, roots["hermes"])
        for (client, name), rows in zip(tasks, results):
            save_input(db, client, roots[client], name, files[client][name], rows)
    return hermes_found


def refresh_hermes(db, root):
    path = Path(root)
    try:
        stat = path.stat()
    except FileNotFoundError:
        changed_inputs(db, "hermes", root, {})
        return False
    if not path.is_file():
        changed_inputs(db, "hermes", root, {})
        return False
    marks = ",".join("?" * len(HERMES_SOURCES))
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as source:
        source.execute("BEGIN")  # Session keys and bodies must see the same snapshot.
        sessions = {}
        stamps = {}
        for sid, kind, cwd, revision in source.execute(
                f"""SELECT id, source, cwd, transcript_revision FROM sessions
                    WHERE parent_session_id IS NULL AND source IN ({marks})""", HERMES_SOURCES):
            # Count stored rows (including archived ones) and track their highest ID, as a
            # same-length replacement can leave the count alone. Hermes stamps payload rewrites.
            count, head = source.execute(
                "SELECT count(*), max(id) FROM messages WHERE session_id = ?", (sid,)).fetchone()
            sessions[sid] = (kind, cwd)
            stamps[sid] = [stat.st_dev, stat.st_ino, kind, cwd, count, head, revision]
        for sid in changed_inputs(db, "hermes", root, stamps):
            rows = (cache_row(cwd, record) for cwd, record in hermes_session(source, sid, *sessions[sid]))
            save_input(db, "hermes", root, sid, stamps[sid], rows)
    return True


def cached_hits(db, client, root, display_root, project, since, rx):
    hermes = client == "hermes"
    since_ts = datetime.fromisoformat(since).replace(tzinfo=timezone.utc).timestamp() if hermes and since else 0
    project_dirs = {}
    for name, ts, cwd, text, metadata in db.execute(
            """SELECT inputs.name, records.timestamp, records.cwd, records.text, records.metadata
               FROM inputs JOIN records ON records.input = inputs.id
               WHERE inputs.client = ? AND inputs.root = ?""", (client, root)):
        if project and project not in cwd:
            if client != "claude":
                continue
            if name not in project_dirs:
                project_dirs[name] = project in Path(name).parent.name.lower()
            if not project_dirs[name]:
                continue
        outside_window = ts < since_ts if hermes else before_since(ts, since)
        if outside_window or not rx.search(text):
            continue
        record = json.loads(metadata)
        record["text"] = text
        if hermes:
            record["timestamp"] = datetime.fromtimestamp(ts).astimezone().isoformat()
            record["source"] = f"{display_root} {record['source']}"
        if "question_answers" in record:
            record["match_locations"] = answer_matches(record["question_answers"], rx)
        yield record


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
    ap.add_argument("--cache", type=Path, default=Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
                    / "project-docs/owner-messages.sqlite", help="owner-message cache path")
    ap.add_argument("--claude-root", default=str(Path.home() / ".claude/projects"))
    ap.add_argument("--codex-root", default=str(Path.home() / ".codex/sessions"))
    ap.add_argument("--hermes-db", default=str(Path.home() / ".hermes/state.db"))
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--no-codex", action="store_true")
    ap.add_argument("--no-hermes", action="store_true")
    args = ap.parse_args()
    if args.max < 0 or args.jobs < 1:
        ap.error("--max must be nonnegative and --jobs positive")

    rx = re.compile(args.pattern, 0 if args.case else re.IGNORECASE)
    display_roots = {client: root for client, root in
                     (("claude", args.claude_root), ("codex", args.codex_root), ("hermes", args.hermes_db))
                     if not getattr(args, f"no_{client}")}
    roots = {client: str(Path(root).absolute()) for client, root in display_roots.items()}
    args.cache.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        args.cache.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        pass
    with closing(sqlite3.connect(args.cache, timeout=180)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        init_cache(db)
        args.cache.chmod(0o600)
        # Inventory after taking the lock so a concurrent run cannot refresh from an older listing.
        files = {}
        for client, paths in (("claude", claude_paths), ("codex", codex_paths)):
            if client in roots:
                stamps = files[client] = {}
                for path in paths(Path(display_roots[client])):
                    try:
                        stat = path.stat()
                    except FileNotFoundError:
                        continue
                    stamps[str(path)] = [stat.st_size, stat.st_mtime_ns, stat.st_ino, stat.st_ctime_ns]
        searched = [f"{len(stamps)} {client.capitalize()} transcript(s)" for client, stamps in files.items()]
        missing = [root for root in display_roots.values() if not Path(root).exists()]
        searched_roots = list(files)
        if refresh_inputs(db, roots, files, args.jobs):
            searched.append("Hermes")
            searched_roots.append("hermes")
        project = (args.project or "").lower()
        hits = [hit for client in searched_roots
                for hit in cached_hits(db, client, roots[client], display_roots[client], project, args.since, rx)]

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
