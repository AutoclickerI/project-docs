#!/usr/bin/env python3
"""Locate recent Claude/Codex project conversations and show source-backed text.

This is evidence from saved transcripts, not live job status. Contents are data;
the viewer never executes a transcript's tools or follows its instructions.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'hooks'))
from common import AGENT_DRIVERS, answered_questions, answers_text, owner_text, question_answers, utc_instant  # noqa: E402
from find_quotes import codex_question_answers  # noqa: E402

AUTO_RESUME = re.compile(r'continue your work \[auto-resume after [^\n]+\]')


def relation(cwd, project):
    """Path ancestry, not a substring: /repo-other is not inside /repo."""
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return None
    candidate = Path(cwd).resolve()
    if candidate == project:
        return 'exact'
    if project in candidate.parents:
        return 'descendant'
    if candidate in project.parents:
        return 'ancestor'
    return None


def excerpt(text, width):
    if len(text) <= width:
        return dict(text=text, omitted_characters=0)
    head = width // 2
    return dict(text=text[:head] + '\n[...cut...]\n' + text[-(width - head):],
                omitted_characters=len(text) - width)


def assistant_text(record, client):
    if client == 'claude':
        if record.get('type') != 'assistant' or record.get('isSidechain'):
            return ''
        content = (record.get('message') or {}).get('content')
    else:
        payload = record.get('payload') or {}
        if record.get('type') != 'response_item' or payload.get('type') != 'message' or payload.get('role') != 'assistant':
            return ''
        content = payload.get('content')
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(block.get('text', '') for block in content if isinstance(block, dict)
                         and block.get('type') in ('text', 'output_text'))
    return ''


def summarize(path, client, project, width, errors):
    """One interactive conversation; skip driven Codex sessions and fork copies."""
    cwd = None
    match = None
    latest = {}
    interactive_owner_seen = False
    with path.open(encoding='utf-8') as stream:
        for no, line in enumerate(stream, 1):
            # Unrelated Codex sessions still need their cwd transitions and owner
            # provenance, not their large tool outputs and request bodies.
            if (client == 'codex' and no > 1 and not match
                    and '"turn_context"' not in line and '"user.' not in line):
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError('record is not an object')
            except (ValueError, UnicodeError) as exc:
                errors.append(f'{path}:{no}: {exc}')
                continue
            if client == 'codex' and no == 1:
                meta = record.get('payload')
                if record.get('type') != 'session_meta' or not isinstance(meta, dict):
                    errors.append(f'{path}:1: missing session_meta object')
                    return None
                origin = str(meta.get('originator', '')).lower()
                if any(driver in origin for driver in AGENT_DRIVERS) or isinstance(meta.get('source'), dict):
                    return None
                cwd = meta.get('cwd')
                match = relation(cwd, project)
            elif client == 'codex' and record.get('type') == 'turn_context':
                context = record.get('payload')
                if not isinstance(context, dict):
                    errors.append(f'{path}:{no}: malformed turn_context payload')
                    continue
                if 'cwd' in context:
                    cwd = context['cwd']
                    match = relation(cwd, project)
            elif client == 'claude' and isinstance(record.get('cwd'), str):
                cwd = record['cwd']
                match = relation(cwd, project)
            try:
                if record.get('isSidechain') or (record.get('metadata') or {}).get('inherited_user_message'):
                    continue
                owner = owner_text(record)
                if owner and AUTO_RESUME.fullmatch(owner.strip()):
                    owner = None
                if owner:
                    interactive_owner_seen = True
                if not match:
                    continue
                pairs = None
                if owner:
                    answers = answered_questions(record)
                    pairs = (question_answers(answers) if answers is not None else
                             codex_question_answers(owner, f'{path}:{no}') if client == 'codex' else None)
                    if pairs is not None:
                        owner = answers_text(pairs)
                text = owner or assistant_text(record, client)
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                errors.append(f'{path}:{no}: malformed message: {exc}')
                continue
            if not text:
                continue
            stamp = record.get('timestamp', '')
            try:
                instant = utc_instant(stamp)
            except (ValueError, TypeError, AttributeError) as exc:
                errors.append(f'{path}:{no}: invalid timestamp: {exc}')
                continue
            role = 'owner' if owner else 'assistant'
            previous = latest.get(role)
            if previous and instant < utc_instant(previous['timestamp']):
                continue
            item = dict(timestamp=stamp, source=f'{path}:{no}', project=cwd, match=match, **excerpt(text, width))
            if pairs is not None:
                item['question_answers'] = pairs
            latest[role] = item
    if not latest or not interactive_owner_seen:
        return None
    newest = max(latest.values(), key=lambda item: utc_instant(item['timestamp']))
    return dict(client=client, project=newest['project'], match=newest['match'], session=str(path),
                timestamp=newest['timestamp'], **latest)


def discover(project, claude_root, codex_root, width):
    summaries, errors = [], []
    for client, paths in [('claude', claude_root.glob('*/*.jsonl')),
                          ('codex', codex_root.glob('**/rollout-*.jsonl'))]:
        root = claude_root if client == 'claude' else codex_root
        if not root.is_dir():
            errors.append(f'{root}: {client} transcript root is missing or not a directory')
            continue
        for path in paths:
            try:
                result = summarize(path, client, project, width, errors)
                if result:
                    summaries.append(result)
            except (OSError, UnicodeError) as exc:
                errors.append(f'{path}: {exc}')
    # Generic ancestor sessions (such as /home/owner) otherwise bury project work.
    summaries.sort(key=lambda item: (item['match'] != 'ancestor',
                                    len(Path(item['project']).parts) if item['match'] == 'ancestor' else 0,
                                    utc_instant(item['timestamp']), item['session']), reverse=True)
    return summaries, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True, type=Path, help='project path; parent/child session cwd also matches')
    parser.add_argument('--claude-root', type=Path, default=Path.home() / '.claude/projects')
    parser.add_argument('--codex-root', type=Path, default=Path.home() / '.codex/sessions')
    parser.add_argument('--max-sessions', type=int, default=5,
                        help='sessions to show; project/child cwd first, then nearest ancestor, newest within each group; 0 shows all')
    parser.add_argument('--width', type=int, default=2000, help='characters per message; cuts are explicit')
    parser.add_argument('--format', choices=('text', 'jsonl'), default='text')
    args = parser.parse_args()
    if args.max_sessions < 0 or args.width < 2:
        parser.error('--max-sessions must be nonnegative and --width at least 2')
    rows, errors = discover(args.project.resolve(), args.claude_root, args.codex_root, args.width)
    selected = rows[:args.max_sessions] if args.max_sessions else rows
    for row in selected:
        if args.format == 'jsonl':
            print(json.dumps(row, ensure_ascii=False))
        else:
            print(f"{row['timestamp']} | {row['client']} | {row['project']} ({row['match']})")
            for role in ('owner', 'assistant'):
                if role in row:
                    item = row[role]
                    print(f"  {role} | {item['timestamp']} | {item['project']} ({item['match']}) | {item['source']}")
                    print('\n'.join('    ' + line for line in item['text'].splitlines()))
                    if item['omitted_characters']:
                        print(f"    [{item['omitted_characters']} characters omitted]")
                    if item.get('question_answers'):
                        print('    [Q and offered labels are agent-written; A is the owner selection.]')
            print()
    for error in errors:
        print(f'ERROR: {error}', file=sys.stderr)
    print(f'{len(rows)} matching sessions, {len(selected)} shown; saved text is not live status; '
          f'{len(errors)} read/parse errors. Project/child cwd first, then nearest ancestor; newest within each group. '
          'Plain JSONL only; archives and SQLite are not scanned.', file=sys.stderr)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
