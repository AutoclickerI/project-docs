"""Reading Claude Code and Codex transcripts: the owner's own messages, told from an agent's by record structure."""
import json
import re
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

AGENT_DRIVERS = ("claude", "codex_exec")    # Codex originators whose user-role messages another agent writes
# How a note queued into an idle Codex session (`codex queue`) by the former inbox hook starts; Codex recorded it as
# user text, and Codex transcripts up to 2026-11-11 still hold such turns.
INBOX_TURN = "<system-reminder>\n[agent-hooks inbox"



def utc_instant(value):
    """An ISO timestamp as a UTC instant, for ordering and UTC date filtering independent of local TZ. A timestamp
    without a timezone raises: reading it as local time would move it across a date boundary."""
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError(f"timestamp has no timezone: {value!r}")
    return stamp.astimezone(timezone.utc)


CODEX_REPLY = re.compile(r"<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>", re.S)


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


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") in ("text", "input_text"))
    return ""


def answered_questions(rec):
    """The question-tool result of a Claude user record (its toolUseResult), or None."""
    result = rec.get("toolUseResult")
    answered = rec.get("type") == "user" and isinstance(result, dict) and isinstance(result.get("answers"), dict)
    return result if answered else None


def question_answers(result):
    """A question-tool result as (agent question, owner answer, owner note) pairs; each question stays apart from the
    owner's answer and note, and the options the agent offered are kept for provenance."""
    notes = result.get("annotations") or {}
    questions = {q["question"]: q for q in result.get("questions", []) if isinstance(q, dict) and "question" in q}
    pairs = []
    for question, answer in result["answers"].items():
        note = notes.get(question).get("notes") if isinstance(notes.get(question), dict) else None
        pair = dict(agent_question=question, owner_answer=answer)
        if question in questions:
            labels = [o["label"] for o in questions[question].get("options", [])
                      if isinstance(o, dict) and isinstance(o.get("label"), str)]
            pair["agent_offered_labels"] = labels
            # False does not establish free text: multi-select answers may join several labels.
            pair["answer_matches_offered_label"] = answer in labels
        if note is not None:
            pair["owner_note"] = note
        pairs.append(pair)
    return pairs


def answers_text(pairs):
    """The owner's choices in question-tool answers, as one line per question."""
    lines = []
    for pair in pairs:
        note = pair.get("owner_note")
        lines.append(f'Q: "{pair["agent_question"]}" A: "{pair["owner_answer"]}"' + (f' Note: "{note}"' if note else ""))
    return "(question-tool answers) " + "\n".join(lines)


def session_meta(first_line, path):
    """The payload of a Codex rollout's session_meta header line, {} for any other first line. A header that does not
    parse raises: guessing its originator would let a thread another agent drives pass for the owner's."""
    if '"session_meta"' not in first_line:
        return {}
    error = ValueError(f"malformed session_meta header in {path}")
    try:
        payload = json.loads(first_line)["payload"]
    except (ValueError, KeyError, TypeError) as exc:
        raise error from exc
    if not isinstance(payload, dict):
        raise error
    return payload


def agent_driven_codex_session(meta):
    """Codex records a subagent's source as an object."""
    origin = str(meta.get("originator", "")).lower()
    return isinstance(meta.get("source"), dict) or any(driver in origin for driver in AGENT_DRIVERS)


def owner_text(rec):
    """The human's text in a transcript record, or None. Authorship comes from the record's structure, never its
    first characters: Claude Code marks what the human typed origin.kind "human" (queued or not) and keeps
    question-tool answers in toolUseResult; Codex names the kind of each content item under the user role,
    "user.text", "user.image" or "user.goal" for the human's and others ("environments.environment_context",
    "agents_md.instructions", "goal.internal_context", ...) for what it adds itself. The one exception is a turn
    this harness queued (INBOX_TURN), which Codex recorded as user text: it is known by its opening text."""
    if rec.get("type") == "attachment":                                         # Claude: typed while busy
        att = rec.get("attachment") or {}
        if att.get("type") == "queued_command" and (att.get("origin") or {}).get("kind") == "human":
            return _text(att.get("prompt"))
    elif rec.get("type") == "user":                                             # Claude
        if rec.get("isSidechain") or rec.get("isMeta") or rec.get("isCompactSummary"):
            return None
        answered = answered_questions(rec)
        if answered is not None:
            return answers_text(question_answers(answered)) if answered["answers"] else None
        if (rec.get("origin") or {}).get("kind") == "human":
            return _text((rec.get("message") or {}).get("content"))
    elif rec.get("type") == "response_item":                                    # Codex
        payload = rec.get("payload") or {}
        if payload.get("type") == "message" and payload.get("role") == "user":
            kinds = (payload.get("internal_chat_message_metadata_passthrough") or {}).get("content_item_kinds") or []
            text = "\n".join(item["text"] for item, kind in zip(payload.get("content") or [], kinds)
                              if str(kind).startswith("user.") and isinstance(item, dict) and "text" in item)
            return None if text.startswith(INBOX_TURN) else text
    return None


def owner_records(transcript_path):
    """Yield (line, record, text) for each message the human typed or answered in a question tool, from a Claude
    Code or Codex transcript; line is the record's 1-based line in the file and text is owner_text(record). A
    Codex thread that another agent drives (session_meta.originator or source) has none. A Codex record gets the working
    directory in effect at its line as "cwd": session_meta's, then each turn_context's."""
    path = Path(transcript_path or "")
    if not path.is_file():
        return
    cwd = None
    with closing(transcript_lines(path)) as fh:
        for no, line in enumerate(fh, 1):
            if no == 1:
                meta = session_meta(line, path)
                if agent_driven_codex_session(meta):
                    return
                cwd = meta.get("cwd")
            if '"turn_context"' in line:                   # any spacing or key order; the parse decides
                try:
                    rec = json.loads(line)
                    if rec.get("type") == "turn_context":
                        cwd = rec["payload"].get("cwd", cwd)
                        continue
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            # Owner records contain one of these keys; the many tool and model records skip the JSON parse.
            if '"human"' not in line and '"answers"' not in line and '"user.' not in line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = owner_text(rec)
            if text and text.strip():
                if cwd is not None:
                    rec.setdefault("cwd", cwd)
                yield no, rec, text


def transcript_lines(path, errors="replace"):
    """Stream plain or zstd-compressed JSONL as UTF-8 text; line numbers refer to decompressed text.

    Fully read archives must decode successfully. Closing this iterator early (for
    example after identifying an agent-driven thread) terminates and reaps the
    decoder without mistaking that intentional cancellation for corrupt evidence.
    errors is the text decoding policy for bytes that are not UTF-8.
    """
    path = Path(path)
    if path.suffix != ".zst":
        with open(path, encoding="utf-8", errors=errors) as source:
            yield from source
        return
    with subprocess.Popen(["zstd", "-q", "-d", "-c", "--", str(path)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors=errors) as decoder:
        try:
            yield from decoder.stdout
            error = decoder.stderr.read().strip()
            if decoder.wait():
                raise ValueError(f"cannot decompress transcript {path}: {error}")
        finally:
            if decoder.poll() is None:
                decoder.terminate()
