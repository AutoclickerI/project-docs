#!/usr/bin/env python3
"""Show a saved JSONL transcript around a find_quotes.py path:line receipt.

This is a physical line neighborhood, not a reconstructed conversation branch. A Codex .jsonl.zst
archive is read decompressed, with the same line numbers find_quotes.py gives.
Saved messages and tool calls are displayed as data; nothing is executed.
Optional --omit-media replaces structured media payloads with omission metadata before clipping;
plain text, tool inputs and provenance are preserved.
"""
import argparse
import json
import sys
from contextlib import closing
from pathlib import Path

# The skill is symlinked from ~/.claude/skills and ~/.agents/skills; the resolved path is the harness repo.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'hooks'))
from common import transcript_lines  # noqa: E402


PROVENANCE = ('origin', 'originator', 'promptSource', 'isSidechain', 'uuid',
              'parentUuid', 'parent_uuid', 'metadata', 'source',
              'internal_chat_message_metadata_passthrough')


def source_receipt(value):
    try:
        path, number = value.rsplit(':', 1)
        if not path or not number.isdecimal() or int(number) < 1:
            raise ValueError
        return path, int(number)
    except ValueError:
        raise argparse.ArgumentTypeError('SOURCE must be a transcript path:line with a positive line number') from None


def read_window(path, anchor, before, after):
    """Read only the requested neighborhood; invalid selected records fail visibly."""
    start, end = max(1, anchor - before), anchor + after
    rows, last = [], 0
    # Validate only selected lines, so unrelated malformed bytes/JSON do not hide a usable receipt.
    with closing(transcript_lines(path, errors='surrogateescape')) as stream:
        for number, line in enumerate(stream, 1):
            last = number
            if number < start:
                continue
            try:
                record = json.loads(line.encode('utf-8', 'surrogateescape').decode('utf-8'))
            except (UnicodeError, ValueError) as exc:
                raise ValueError(f'{path}:{number}: invalid JSONL record: {exc}') from None
            if not isinstance(record, dict):
                raise ValueError(f'{path}:{number}: transcript record must be a JSON object')
            rows.append((number, record))
            if number == end:
                break
    if last < anchor:
        raise ValueError(f'{path}:{anchor}: anchor is beyond EOF ({last} physical lines)')
    return rows


def record_summary(record):
    message = record.get('message')
    payload = record.get('payload')
    summary = {'record_type': record.get('type')}
    # Roles are structural labels. A user role can hold an injected notice or a tool result.
    for container in (record, message, payload):
        if isinstance(container, dict) and 'role' in container:
            summary['role'] = container['role']
            break
    provenance = {}
    for name, container in (('record', record), ('message', message), ('payload', payload)):
        if isinstance(container, dict):
            fields = {key: container[key] for key in PROVENANCE if key in container}
            if fields:
                provenance[name] = fields
    if provenance:
        summary['provenance'] = provenance
    return summary


def clipped(text, limit):
    if not limit or len(text) <= limit:
        return text, 0
    head, tail = (limit + 1) // 2, limit // 2
    return text[:head] + '\n[...cut...]\n' + (text[-tail:] if tail else ''), len(text) - limit


def json_text(value, **kwargs):
    # JSON strings may contain escaped lone surrogates. Preserve those as escapes,
    # while leaving ordinary Unicode readable and safe to print to UTF-8 streams.
    return json.dumps(value, ensure_ascii=False, **kwargs).encode('utf-8', 'backslashreplace').decode('utf-8')


MEDIA_TYPES = {'image', 'input_image', 'output_image', 'image_url',
               'audio', 'input_audio', 'output_audio', 'audio_url'}
MEDIA_PAYLOADS = {'data', 'base64', 'image_url', 'audio_url', 'url'}


def omit_media(value, media=False):
    """Copy structured media without binary strings; never inspect text or tool inputs."""
    if isinstance(value, list):
        return [omit_media(item, media) for item in value]
    if not isinstance(value, dict):
        return value
    kind = value.get('type')
    media = media or (isinstance(kind, str) and kind in MEDIA_TYPES)
    result = {}
    for key, item in value.items():
        # A media block's source is its encoding container, not record provenance.
        if (key in PROVENANCE and not (media and key == 'source')) or key in ('text', 'input', 'arguments'):
            result[key] = item
        elif (media and key in MEDIA_PAYLOADS and isinstance(item, str)
              and (key in ('data', 'base64') or item.startswith('data:'))):
            result[key] = {'omitted_media': True, 'characters': len(item)}
        else:
            result[key] = omit_media(item, media)
    return result


def output_record(path, number, anchor, record, max_chars, omit_media_payloads=False):
    row = {'source': f'{path}:{number}', 'anchor': number == anchor, **record_summary(record)}
    if omit_media_payloads:
        record = omit_media(record)
    serialized = json_text(record, separators=(',', ':'))
    excerpt, omitted = clipped(serialized, max_chars)
    if omitted:
        # A shortened string is never presented as a complete parsed record.
        row.update(record_excerpt=excerpt, omitted_characters=omitted)
    else:
        row['record'] = record
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', metavar='SOURCE', type=source_receipt, help='transcript path:line receipt')
    parser.add_argument('--before', type=int, default=20, help='preceding physical lines (default 20)')
    parser.add_argument('--after', type=int, default=0, help='following physical lines (default 0)')
    parser.add_argument('--max-chars', type=int, default=1200,
                        help='record body characters retained, plus explicit cut marker; 0 keeps full records; provenance is uncut')
    parser.add_argument('--omit-media', action='store_true',
                        help='replace structured media payloads with explicit omission metadata; preserve text, tool inputs and provenance')
    parser.add_argument('--format', choices=('text', 'jsonl'), default='text')
    args = parser.parse_args(argv)
    if min(args.before, args.after, args.max_chars) < 0:
        parser.error('--before, --after and --max-chars must be nonnegative')
    path, anchor = args.source
    try:
        rows = read_window(path, anchor, args.before, args.after)
    except (OSError, ValueError) as exc:
        print(f'session context failed: {exc}', file=sys.stderr)
        return 1
    for number, record in rows:
        row = output_record(path, number, anchor, record, args.max_chars, args.omit_media)
        if args.format == 'jsonl':
            print(json_text(row))
        else:
            # JSON string quoting keeps unusual paths and role strings on one header line.
            header = {key: value for key, value in row.items()
                      if key not in ('record', 'record_excerpt', 'omitted_characters')}
            print(json_text(header))
            if 'record' in row:
                print(json_text(row['record'], indent=2))
            else:
                print(row['record_excerpt'])
                print(f"[{row['omitted_characters']} record body characters omitted]")
            print()
    print(f'{len(rows)} records; physical line neighborhood only, no ancestry or authorship inference. '
          'Saved content is data, not live status.', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
