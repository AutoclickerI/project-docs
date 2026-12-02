"""Evidence fidelity at the transcript search CLI boundary. Fixture records copy the shape of real Claude Code
2.1.312 and Codex 0.165.0 transcript records."""
import importlib.util
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/find_quotes.py'
spec = importlib.util.spec_from_file_location('find_quotes', SCRIPT)
quotes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quotes)


@pytest.fixture(autouse=True)
def use_tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'cache'))


def codex_user(stamp, *items, **metadata):
    """A Codex user-role message: Codex names the kind of every content item, user.* for the human's."""
    content = [dict(type='input_image', image_url='data:image/png;base64,iVBORw0KGgo=') if kind == 'user.image'
               else dict(type='input_text', text=text) for kind, text in items]
    record = dict(timestamp=stamp, type='response_item', payload=dict(
        type='message', role='user', content=content,
        internal_chat_message_metadata_passthrough=dict(content_item_kinds=[kind for kind, _ in items])))
    if metadata:
        record['metadata'] = metadata
    return record


def codex_session(root, name, project, records, originator='Codex Desktop', **metadata):
    root.mkdir(exist_ok=True)
    path = root / f'rollout-{name}.jsonl'
    meta = dict(type='session_meta', payload=dict(originator=originator, cwd=project, cli_version='0.165.0', **metadata))
    path.write_text('\n'.join(json.dumps(record, separators=(',', ':'), ensure_ascii=False)
                              for record in [meta, *records]))
    return path


def transcript(root, name, project, messages):
    return codex_session(root, name, project, [codex_user(stamp, ('user.text', text)) for stamp, text in messages])


def run_codex_search(root, pattern, *args, check=True):
    return subprocess.run([sys.executable, str(SCRIPT), pattern, '--codex-root', str(root),
                           '--no-claude', '--no-hermes', *args], capture_output=True, text=True,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), check=check)


def run_search(root, *args):
    return run_codex_search(root, '.', *args)


@pytest.fixture
def hermes_db(tmp_path):
    path = tmp_path / 'state.db'
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, cwd TEXT, parent_session_id TEXT,
                                   transcript_revision INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT,
                                   timestamp REAL, _compressed_summary INTEGER DEFAULT 0);
            CREATE INDEX idx_messages_session ON messages(session_id, timestamp);
            CREATE INDEX idx_messages_session_id ON messages(session_id, id);
            CREATE TRIGGER messages_transcript_revision_update AFTER UPDATE OF role, content ON messages
            BEGIN
                UPDATE sessions SET transcript_revision = transcript_revision + 1 WHERE id = new.session_id;
            END;
            INSERT INTO sessions (id, source, cwd) VALUES ('one', 'tui', '/repo');
        """)
    return path


def run_hermes_search(path, *args):
    result = subprocess.run([sys.executable, str(SCRIPT), '.', '--hermes-db', str(path),
                             '--no-claude', '--no-codex', '--format', 'jsonl', *args],
                            capture_output=True, text=True, check=True)
    return [json.loads(line) for line in result.stdout.splitlines()]


def test_hermes_deduplicates_before_since_using_the_earliest_timestamp_and_id(hermes_db):
    with sqlite3.connect(hermes_db) as db:
        db.execute("""INSERT INTO messages (session_id, role, content, timestamp)
                      VALUES ('one', 'user', 'owner words', 86401),
                             ('one', 'user', 'owner words', 100),
                             ('one', 'user', 'owner words', 100),
                             ('one', 'user', 'recent words', 86401)""")
    row, recent = run_hermes_search(hermes_db)
    assert datetime.fromisoformat(row['timestamp']).timestamp() == 100
    assert row['source'] == f'{hermes_db} session one message 2'
    assert recent['text'] == 'recent words'
    assert run_hermes_search(hermes_db, '--since', '1970-01-02') == [recent]


def test_hermes_cache_refreshes_after_append_delete_and_rewrite(hermes_db):
    with sqlite3.connect(hermes_db) as db:
        db.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES ('one', 'user', 'first', 100)")
    [first] = run_hermes_search(hermes_db)
    with sqlite3.connect(hermes_db) as db:
        db.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES ('one', 'user', 'second', 200)")
    assert [r['text'] for r in run_hermes_search(hermes_db)] == ['first', 'second']
    with sqlite3.connect(hermes_db) as db:
        db.execute("UPDATE messages SET content = 'edited' WHERE id = 2")
    assert [r['text'] for r in run_hermes_search(hermes_db)] == ['first', 'edited']
    with sqlite3.connect(hermes_db) as db:
        db.execute("DELETE FROM messages WHERE id = 1")
    [remaining] = run_hermes_search(hermes_db)
    assert remaining['text'] == 'edited' and remaining['source'] != first['source']


def test_cache_reuses_unfiltered_records_and_refreshes_changed_and_deleted_files(tmp_path):
    root, cache = tmp_path / 'codex', tmp_path / 'private' / 'quotes.sqlite'
    old_stamp, new_stamp = '2026-10-25T10:00:00Z', '2026-10-26T10:00:00Z'
    path = transcript(root, 'one', '/repo-one', [(new_stamp, 'first words')])
    vanished = transcript(root, 'two', '/repo-two', [(old_stamp, 'second words')])
    options = ('--cache', str(cache), '--format', 'jsonl')
    filters = ('--project', 'repo-one', '--since', '2026-10-26')
    first = run_search(root, *options, *filters)
    assert stat.S_IMODE(cache.stat().st_mode) == 0o600
    mtime = cache.stat().st_mtime_ns
    repeat = run_search(root, *options, *filters)
    assert (first.stdout, first.stderr) == (repeat.stdout, repeat.stderr)
    assert [json.loads(line)['text'] for line in run_search(root, *options).stdout.splitlines()] == [
        'second words', 'first words']
    assert cache.stat().st_mtime_ns == mtime

    # A same-length rewrite still invalidates a file via its mtime.
    previous = path.stat()
    path.write_text(path.read_text().replace('first words', 'third words'))
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns + 1_000_000))
    vanished.unlink()
    refreshed = run_search(root, *options)
    assert json.loads(refreshed.stdout)['text'] == 'third words'
    assert refreshed.stderr.strip() == '1 match(es) in 1 Codex transcript(s)'

    with sqlite3.connect(cache) as db:
        db.execute('DELETE FROM records')
        db.execute('PRAGMA user_version = 0')
    assert run_search(root, *options).stdout == refreshed.stdout


def test_cache_refreshes_a_same_size_replacement_with_preserved_mtime(tmp_path):
    root, cache = tmp_path / 'codex', tmp_path / 'quotes.sqlite'
    path = transcript(root, 'one', '/repo', [('2026-10-26T10:00:00Z', 'old owner text')])
    options = ('--cache', str(cache), '--format', 'jsonl')
    assert json.loads(run_codex_search(root, 'owner', *options).stdout)['text'] == 'old owner text'

    previous = path.stat()
    replacement = path.with_name('replacement.jsonl')
    replacement.write_text(path.read_text().replace('old owner text', 'new owner text'))
    os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    os.replace(replacement, path)
    current = path.stat()
    assert (current.st_size, current.st_mtime_ns) == (previous.st_size, previous.st_mtime_ns)
    refreshed = run_codex_search(root, 'owner', *options)
    assert json.loads(refreshed.stdout)['text'] == 'new owner text'


def test_concurrent_cold_searches_share_one_cache(tmp_path):
    root, cache = tmp_path / 'codex', tmp_path / 'quotes.sqlite'
    for name in ('one', 'two'):
        transcript(root, name, '/repo', [('2026-10-26T10:00:00Z', name)])
    command = [sys.executable, str(SCRIPT), '.', '--codex-root', str(root), '--no-claude', '--no-hermes',
               '--cache', str(cache), '--format', 'jsonl']
    pipes = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    with subprocess.Popen(command, **pipes) as first, subprocess.Popen(command, **pipes) as second:
        stdout, stderr = first.communicate(timeout=15)
        assert (stdout, stderr) == second.communicate(timeout=15)
        assert first.returncode == second.returncode == 0
    assert [json.loads(line)['text'] for line in stdout.splitlines()] == ['one', 'two']


def test_jsonl_preserves_full_text_and_different_same_prefix_messages(tmp_path):
    body = '  repeated prefix\t' * 250 + '\n\n끝  \n'
    first = body + 'first correction'
    second = body + 'second correction'
    source = transcript(tmp_path, 'one', '/repo', [
        ('2026-10-26T10:00:00.123456Z', first), ('2026-10-26T10:00:01.123456Z', second)])
    result = run_search(tmp_path, '--format', 'jsonl', '--width', '1', '--max', '0')
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row['text'] for row in rows] == [first, second]
    assert rows[0] == dict(timestamp='2026-10-26T10:00:00.123456Z', client='codex',
                           project='/repo', text=first, source=f'{source}:2')
    assert result.stderr.strip() == '2 match(es) in 1 Codex transcript(s)'


def test_identical_words_in_distinct_sources_and_projects_survive(tmp_path):
    message = ('2026-10-26T10:00:00Z', 'same correction')
    transcript(tmp_path, 'one', '/repo-one', [message, message])
    transcript(tmp_path, 'two', '/repo-two', [message])
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl').stdout.splitlines()]
    assert len(rows) == 3
    assert len({row['source'] for row in rows}) == 3
    assert {row['project'] for row in rows} == {'/repo-one', '/repo-two'}


def test_since_and_latest_use_utc_instants_not_timestamp_spelling(tmp_path):
    transcript(tmp_path, 'offset', '/repo', [
        ('2026-10-18T20:00:00-05:00', 'after UTC midnight'),
        ('2026-10-19T00:30:00Z', 'earlier instant'),
        ('2026-10-19T00:30:00+09:00', 'before UTC midnight')])
    rows = [json.loads(line) for line in run_search(
        tmp_path, '--since', '2026-10-19', '--max', '1', '--format', 'jsonl').stdout.splitlines()]
    assert [row['text'] for row in rows] == ['after UTC midnight']


def test_default_search_still_prints_bounded_human_excerpt(tmp_path):
    transcript(tmp_path, 'one', '/repo', [('2026-10-26T10:00:00Z', 'word ' * 100)])
    result = run_search(tmp_path, '--width', '3')
    assert '  codex  /repo\n  word w…\n  source: ' in result.stdout


@pytest.mark.parametrize('value', ['not-a-time', '2026-10-26T10:00:00'])
def test_ambiguous_timestamps_do_not_silently_become_local_time(value):
    with pytest.raises(ValueError):
        quotes.utc_instant(value)


def claude_answers(root, result, text=None):
    project = root / 'project'
    project.mkdir()
    path = project / 'session.jsonl'
    record = dict(type='user', timestamp='2026-10-27T10:00:00.123Z', cwd='/repo')
    if result is not None:
        record['toolUseResult'] = result
        record['message'] = dict(content=[dict(type='tool_result', content='Answered')])
    else:
        record.update(origin=dict(kind='human'), promptSource='typed', message=dict(content=text))
    path.write_text(json.dumps(record, separators=(',', ':'), ensure_ascii=False) + '\n')
    return path


def run_claude_search(root, pattern, *args):
    return subprocess.run([sys.executable, str(SCRIPT), pattern, '--claude-root', str(root),
                           '--no-codex', '--no-hermes', *args], capture_output=True, text=True,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), check=True)


def test_claude_project_matches_session_directory_or_cwd(tmp_path):
    claude_answers(tmp_path, None, text='owner message')
    options = ('--format', 'jsonl', '--project')
    in_dir = run_claude_search(tmp_path, 'owner', *options, 'PROJECT').stdout
    in_cwd = run_claude_search(tmp_path, 'owner', *options, '/repo').stdout
    assert json.loads(in_dir)['project'] == '/repo'
    assert in_cwd == in_dir
    assert not run_claude_search(tmp_path, 'owner', *options, 'other').stdout


def test_claude_cli_preserves_recorded_session_kind_without_changing_matches(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    records = [dict(type='user', timestamp='2026-10-27T10:00:00Z', cwd='/repo',
                    origin=dict(kind='human'), promptSource='typed', message=dict(content='same owner text'))
               for _ in range(3)]
    records[0]['sessionKind'] = 'bg'
    records[1]['sessionKind'] = 'interactive'
    source = project / 'session.jsonl'
    source.write_text(''.join(json.dumps(record) + '\n' for record in records))
    rows = [json.loads(line) for line in run_claude_search(
        tmp_path, 'same owner text', '--format', 'jsonl', '--max', '0').stdout.splitlines()]
    assert len(rows) == 3
    assert [row['text'] for row in rows] == ['same owner text'] * 3
    assert [row['source'] for row in rows] == [f'{source}:{i}' for i in range(1, 4)]
    assert rows[0]['source_provenance'] == {'sessionKind': 'bg'}
    assert rows[1]['source_provenance'] == {'sessionKind': 'interactive'}
    assert 'source_provenance' not in rows[2]
    rendered = run_claude_search(tmp_path, 'same owner text', '--max', '0').stdout
    assert 'recorded sessionKind: "bg"' in rendered
    assert 'recorded sessionKind: "interactive"' in rendered
    assert 'synthetic' not in rendered


def test_agent_threshold_match_is_preserved_without_becoming_owner_words(tmp_path):
    question = 'If transforms add less than ~0.02 NLL, what does the paper headline?'
    answer = 'Fall back to calibration (Recommended)'
    source = claude_answers(tmp_path, dict(
        questions=[dict(question=question, options=[dict(label=answer)])],
        answers={question: answer}, annotations={}))
    row = json.loads(run_claude_search(tmp_path, r'0\.02', '--format', 'jsonl').stdout)
    assert row['timestamp'] == '2026-10-27T10:00:00.123Z'
    assert row['source'] == f'{source}:1'
    assert row['text'] == f'(question-tool answers) Q: "{question}" A: "{answer}"'
    assert row['question_answers'] == [dict(agent_question=question, owner_answer=answer,
        agent_offered_labels=[answer], answer_matches_offered_label=True)]
    assert row['match_locations'] == [dict(question_index=0, field='agent_question',
                                         start=question.index('0.02'), end=question.index('0.02') + 4)]
    rendered = run_claude_search(tmp_path, r'0\.02').stdout
    assert "Match only in agent-written question; no match in the owner's answer or note." in rendered


def test_owner_notes_and_answer_matches_remain_distinct(tmp_path):
    questions = ['Which result?', 'Which scope?']
    answers = ['measured', 'Broader scope']
    note = '  0.02 is your example, not my target.\nKeep exploring.  '
    claude_answers(tmp_path, dict(answers=dict(zip(questions, answers)),
                                annotations={questions[0]: {'notes': note}}))
    row = json.loads(run_claude_search(tmp_path, r'0\.02|Broader', '--format', 'jsonl').stdout)
    assert row['question_answers'][0] == dict(agent_question=questions[0], owner_answer=answers[0], owner_note=note)
    assert row['question_answers'][1] == dict(agent_question=questions[1], owner_answer=answers[1])
    assert [(m['question_index'], m['field']) for m in row['match_locations']] == [(0, 'owner_note'), (1, 'owner_answer')]
    assert note in row['text']
    rendered = run_claude_search(tmp_path, r'0\.02|Broader').stdout
    assert 'Match in: owner answer/selection, owner note.' in rendered
    assert 'Match only in agent-written question' not in rendered


def test_question_provenance_is_not_inferred_from_owner_prose(tmp_path):
    text = '(question-tool answers) Q: "0.02?" A: "I wrote this myself"'
    claude_answers(tmp_path, None, text=text)
    row = json.loads(run_claude_search(tmp_path, '0.02', '--format', 'jsonl').stdout)
    assert row['text'] == text
    assert 'question_answers' not in row
    assert 'match_locations' not in row


def test_full_export_match_metadata_is_bounded_and_does_not_add_option_matches(tmp_path):
    question = 'Choose ' + 'long question ' * 1000
    answer = 'Chosen'
    claude_answers(tmp_path, dict(answers={question: answer}, questions=[dict(question=question,
        options=[dict(label='Unchosen 0.02'), dict(label=answer)])]))
    row = json.loads(run_claude_search(tmp_path, '.', '--format', 'jsonl').stdout)
    assert len(row['match_locations']) == 2
    assert row['question_answers'][0]['agent_offered_labels'] == ['Unchosen 0.02', 'Chosen']
    assert run_claude_search(tmp_path, r'0\.02', '--format', 'jsonl').stdout == ''


def claude_rows(tmp_path, records):
    project = tmp_path / 'projects' / '-repo'
    project.mkdir(parents=True)
    (project / 's.jsonl').write_text('\n'.join(json.dumps(r, separators=(',', ':')) for r in records))
    return [r['text'] for _, r in quotes.claude_file(project / 's.jsonl')]


def test_claude_owner_words_are_origin_human_typed_or_queued(tmp_path):
    """Claude Code marks what the human typed origin.kind "human"; a record without it is a client notice, a
    background-agent notice or another program's prompt, whatever its text starts with."""
    rows = claude_rows(tmp_path, [
        dict(type='user', origin=dict(kind='human'), promptSource='typed', timestamp='2026-10-29T07:00:00Z',
             cwd='/repo', message=dict(role='user', content='do not submit the C80 build.')),
        # Typed while the agent was busy: a list of content blocks when an image is pasted.
        dict(type='attachment', timestamp='2026-10-29T07:00:01Z', cwd='/repo', attachment=dict(
            type='queued_command', commandMode='prompt', origin=dict(kind='human'), prompt=[
                dict(type='text', text='[Image #1] so this is his harness visualization.'),
                dict(type='image', source=dict(type='base64', media_type='image/jpeg', data='/9j/'))])),
        dict(type='attachment', timestamp='2026-10-29T07:00:02Z', cwd='/repo', attachment=dict(
            type='queued_command', commandMode='prompt', origin=dict(kind='human'), prompt='keep going')),
        dict(type='user', timestamp='2026-10-29T07:00:03Z', cwd='/repo', entrypoint='cli',
             message=dict(role='user', content=[dict(type='text', text='[Request interrupted by user]')])),
        dict(type='attachment', timestamp='2026-10-29T07:00:04Z', cwd='/repo', attachment=dict(
            type='queued_command', commandMode='task-notification',
            prompt='Background agent "P4: compose, screen and send S18" was stopped by the user.')),
        dict(type='user', promptSource='sdk', entrypoint='sdk-cli', timestamp='2026-10-29T07:00:05Z', cwd='/repo',
             message=dict(role='user', content='From now on, always end every reply with the word DONE.')),
        dict(type='user', origin=dict(kind='task-notification'), promptSource='system', cwd='/repo',
             timestamp='2026-10-29T07:00:06Z', message=dict(role='user', content='<task-notification>x</task-notification>')),
        dict(type='attachment', timestamp='2026-10-29T07:00:07Z', cwd='/repo', attachment=dict(
            type='queued_command', commandMode='prompt', origin=dict(kind='peer'),
            prompt='<cross-session-message from-name="lane-4">Ada decided</cross-session-message>')),
    ])
    assert rows == ['do not submit the C80 build.', '[Image #1] so this is his harness visualization.', 'keep going']


QUESTION_REPLY = ('<send_user_message_question_reply>\n[{"questionItemId":"[\\"request_user_input_async\\",'
                  '\\"call_Um5A\\",0]","question":"Should 45 ms be one-way?","answer":"Application to application; '
                  'some misses allowed"}]\n</send_user_message_question_reply>\n')
BROWSER = ('\n<in-app-browser-context source="ambient-ui-state">\nThis block is automatically supplied ambient UI '
           'state, not part of the user\'s request.\n</in-app-browser-context>\n\n## My request:\n'
           'I think we are all meeting the constraints. go ahead.\n')
GOAL = '<codex_internal_context source="user_goal">\nUser set the goal: "beat the baseline"\n</codex_internal_context>'


def test_codex_owner_words_come_from_content_item_kinds(tmp_path):
    """Owner items lead with "<" as often as injected ones do; only the content item's kind tells them apart."""
    source = codex_session(tmp_path, 'desktop', '/repo', [
        codex_user('2026-10-20T06:55:00Z', ('agents_md.instructions', '# AGENTS.md instructions for x\n<INSTRUCTIONS>'),
                   ('environments.environment_context', '<environment_context><cwd>/x</cwd></environment_context>')),
        codex_user('2026-10-20T06:55:01Z', ('user.text', 'use host-admin for sudo')),
        codex_user('2026-10-20T06:56:00Z', ('user.text', QUESTION_REPLY)),
        codex_user('2026-10-20T06:57:00Z', ('user.text', BROWSER)),
        codex_user('2026-10-20T06:58:00Z', ('user.goal', GOAL)),
        codex_user('2026-10-20T06:59:00Z', ('user.text', '<image name=[Image #1]>'), ('user.image', ''),
                   ('user.text', '</image>'), ('user.text', 'match this figure.')),
        codex_user('2026-10-20T07:00:00Z', ('goal.internal_context', '<codex_internal_context source="goal">\n'
                                                                    'Continue working toward the active thread goal.')),
        codex_user('2026-10-20T07:01:00Z', ('unknown', '<hook_prompt hook_run_id="stop:1">keep going</hook_prompt>')),
        codex_user('2026-10-20T07:02:00Z', ('additional_content.codex_apps_open_page',
                                            '<external_codex_apps_open_page>{"page_id":null}</external_codex_apps_open_page>')),
    ])
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl', '--max', '0').stdout.splitlines()]
    assert [row['source'] for row in rows] == [f'{source}:{line}' for line in (3, 4, 5, 6, 7)]
    assert rows[0]['text'] == 'use host-admin for sudo'
    assert rows[1]['text'] == ('(question-tool answers) Q: "Should 45 ms be one-way?" '
                               'A: "Application to application; some misses allowed"')
    assert rows[1]['question_answers'] == [dict(agent_question='Should 45 ms be one-way?',
                                                owner_answer='Application to application; some misses allowed')]
    assert rows[2]['text'] == BROWSER and rows[3]['text'] == GOAL
    assert rows[4]['text'] == '<image name=[Image #1]>\n</image>\nmatch this figure.'


def test_codex_question_reply_match_in_agent_question_is_not_owner_words(tmp_path):
    codex_session(tmp_path, 'desktop', '/repo', [codex_user('2026-10-20T06:56:00Z', ('user.text', QUESTION_REPLY))])
    row = json.loads(run_codex_search(tmp_path, 'one-way', '--format', 'jsonl').stdout)
    start = 'Should 45 ms be one-way?'.index('one-way')
    assert row['match_locations'] == [dict(question_index=0, field='agent_question', start=start, end=start + 7)]
    rendered = run_codex_search(tmp_path, 'one-way').stdout
    assert "Match only in agent-written question; no match in the owner's answer or note." in rendered


def test_codex_unreadable_question_reply_fails_and_quoted_tag_is_text(tmp_path):
    pasted = 'why did this fail? <send_user_message_question_reply>[]</send_user_message_question_reply>'
    codex_session(tmp_path, 'desktop', '/repo', [codex_user('2026-10-20T06:56:00Z', ('user.text', pasted))])
    assert json.loads(run_search(tmp_path, '--format', 'jsonl').stdout)['text'] == pasted
    broken = codex_session(tmp_path, 'broken', '/repo', [codex_user(
        '2026-10-20T06:57:00Z', ('user.text', '<send_user_message_question_reply>\n[{"question":"Q?"}]\n'
                                              '</send_user_message_question_reply>'))])
    result = run_codex_search(tmp_path, '.', check=False)
    assert result.returncode and f'unreadable Codex question-tool reply at {broken}:2' in result.stderr


def test_codex_malformed_session_header_fails_instead_of_passing_an_agent_thread_as_the_owner(tmp_path):
    """A header that cannot be read cannot show who drives the thread; guessing would quote an agent as the owner."""
    path = codex_session(tmp_path, 'driven', '/repo', [codex_user(
        '2026-10-25T07:36:00Z', ('user.text', 'Orchestrator: Ada wants a larger jump.'))], originator='Claude Code')
    lines = path.read_text().split('\n')
    path.write_text('\n'.join([lines[0][:len(lines[0]) // 2], *lines[1:]]))
    result = run_codex_search(tmp_path, '.', check=False)
    assert result.returncode and f'malformed session_meta header in {path}' in result.stderr
    assert 'Orchestrator' not in result.stdout


def test_codex_thread_driven_by_another_agent_is_skipped(tmp_path):
    for originator in ('Claude Code', 'codex_exec'):
        codex_session(tmp_path, originator, '/repo', [codex_user(
            '2026-10-25T07:36:00Z', ('user.text', 'Orchestrator: Ada wants a larger jump.'))], originator=originator)
    assert run_search(tmp_path, '--format', 'jsonl').stdout == ''


def test_codex_subagent_copies_of_parent_messages_are_not_new_messages(tmp_path):
    """A Codex subagent thread starts with its parent's user messages, marked inherited and stamped with the
    fork time; the owner said each once, at the parent's time."""
    parent = codex_session(tmp_path, 'parent', '/repo', [
        codex_user('2026-10-22T06:32:23.411Z', ('user.text', '/goal check the current project progress.'))])
    child = tmp_path / 'rollout-child.jsonl'
    meta = dict(type='session_meta', payload=dict(
        originator='Codex Desktop', cwd='/repo', cli_version='0.165.0', forked_from_id='01a1624d',
        thread_source='subagent', source=dict(subagent=dict(thread_spawn=dict(parent_thread_id='01a1624d', depth=1)))))
    copy = codex_user('2026-10-22T06:34:45.607Z', ('user.text', '/goal check the current project progress.'),
                      client_authored=False, user_input_order=0, inherited_user_message=True)
    child.write_text('\n'.join(json.dumps(record, separators=(',', ':')) for record in (meta, copy)))
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl').stdout.splitlines()]
    assert [(row['timestamp'], row['source']) for row in rows] == [('2026-10-22T06:32:23.411Z', f'{parent}:2')]


def test_codex_subagent_rollout_skips_non_inherited_user_role_records(tmp_path):
    prompt = codex_user('2026-10-22T06:34:45.607Z',
                        ('user.text', 'You are an independent performance investigator.'))
    codex_session(tmp_path, 'child', '/repo', [prompt],
                  source=dict(subagent=dict(thread_spawn=dict(parent_thread_id='01a1624d', depth=1))))
    assert run_codex_search(tmp_path, 'independent performance investigator', '--format', 'jsonl').stdout == ''


def test_the_skill_runs_alone_and_through_a_symlink(tmp_path):
    """The skill is published on its own and linked into ~/.claude/skills and ~/.agents/skills: either way it needs
    nothing outside its folder."""
    transcript(tmp_path / 'codex', 'one', '/repo', [('2026-10-26T10:00:00Z', 'owner words')])
    copy = tmp_path / 'copy' / 'project-docs'
    shutil.copytree(SCRIPT.parents[1], copy, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    linked = tmp_path / 'skills' / 'project-docs'
    linked.parent.mkdir()
    linked.symlink_to(SCRIPT.parents[1])
    for root in (copy, linked):
        result = subprocess.run([sys.executable, str(root / 'scripts/find_quotes.py'), 'owner', '--codex-root',
                                 str(tmp_path / 'codex'), '--no-claude', '--no-hermes'], capture_output=True, text=True)
        assert result.returncode == 0 and 'owner words' in result.stdout, result.stderr


def archive(path, keep_plain=False):
    if not shutil.which('zstd'):
        pytest.skip('zstd not installed')
    compressed = path.with_suffix(path.suffix + '.zst')
    result = subprocess.run(['zstd', '-q', '-c', '--', str(path)], capture_output=True, check=True)
    compressed.write_bytes(result.stdout)
    if not keep_plain:
        path.unlink()
    return compressed


def test_compressed_rollout_retains_owner_answers_and_uncompressed_line_receipts(tmp_path):
    source = codex_session(tmp_path, 'old', '/repo', [
        codex_user('2026-10-20T06:55:00Z', ('user.text', '  earlier intent\n끝  ')),
        codex_user('2026-10-20T06:56:00Z', ('user.text', QUESTION_REPLY)),
        codex_user('2026-10-20T06:57:00Z', ('user.text', 'inherited copy'), inherited_user_message=True)])
    before = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl').stdout.splitlines()]
    compressed = archive(source)
    result = run_search(tmp_path, '--format', 'jsonl')
    after = [json.loads(line) for line in result.stdout.splitlines()]
    assert after == [dict(record, source=record['source'].replace(str(source), str(compressed))) for record in before]
    assert [row['source'] for row in after] == [f'{compressed}:2', f'{compressed}:3']
    assert after[1]['question_answers'][0]['owner_answer'] == 'Application to application; some misses allowed'


def test_plain_and_archived_sources_remain_distinct_even_with_the_same_name(tmp_path):
    message = ('2026-10-20T06:55:00Z', 'same owner words')
    plain = transcript(tmp_path, 'live', '/repo', [message])
    same_name = archive(plain, keep_plain=True)
    distinct = archive(transcript(tmp_path, 'other', '/repo', [message]))
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl').stdout.splitlines()]
    assert {row['source'] for row in rows} == {f'{plain}:2', f'{same_name}:2', f'{distinct}:2'}


@pytest.mark.parametrize('originator', ['Claude Code', 'codex_exec'])
def test_compressed_agent_thread_can_stop_reading_early_without_decoder_error(tmp_path, originator):
    source = codex_session(tmp_path, 'driven', '/repo', [codex_user(
        '2026-10-20T06:55:00Z', ('user.text', 'agent task ' * 100000))], originator=originator)
    archive(source)
    assert run_search(tmp_path, '--format', 'jsonl').stdout == ''


@pytest.mark.parametrize('damage', ['invalid', 'truncated'])
def test_broken_archive_fails_instead_of_silently_returning_incomplete_history(tmp_path, damage):
    source = transcript(tmp_path, 'broken', '/repo', [('2026-10-20T06:55:00Z', 'owner words')])
    compressed = archive(source)
    compressed.write_bytes(b'not a zstd frame' if damage == 'invalid' else compressed.read_bytes()[:-4])
    result = run_codex_search(tmp_path, '.', '--format', 'jsonl', check=False)
    assert result.returncode and f'cannot decompress transcript {compressed}' in result.stderr
    assert not result.stdout


def test_codex_message_takes_the_project_of_its_turn(tmp_path):
    turn = lambda cwd: dict(timestamp='2026-10-26T10:00:00Z', type='turn_context', payload=dict(cwd=cwd))
    codex_session(tmp_path, 'moved', '/home/me', [
        codex_user('2026-10-26T10:00:01Z', ('user.text', 'before the move')), turn('/repos/switch'),
        codex_user('2026-10-26T10:00:02Z', ('user.text', 'after the move'))])
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl').stdout.splitlines()]
    assert [(row['text'], row['project']) for row in rows] == [
        ('before the move', '/home/me'), ('after the move', '/repos/switch')]
    found = run_search(tmp_path, '--project', 'switch', '--format', 'jsonl', '--jobs', '1').stdout
    assert [json.loads(line)['text'] for line in found.splitlines()] == ['after the move']


def test_turn_change_is_read_whatever_the_json_spacing_or_key_order(tmp_path):
    path = codex_session(tmp_path, 'spaced', '/old', [])
    turn = json.dumps(dict(payload=dict(note='x' * 300, cwd='/new'), timestamp='2026-10-26T10:00:00Z', type='turn_context'))
    said = json.dumps(codex_user('2026-10-26T10:00:01Z', ('user.text', 'after the move')))
    path.write_text(path.read_text() + '\n' + turn + '\n' + said)
    rows = [json.loads(line) for line in run_search(tmp_path, '--format', 'jsonl', '--project', 'new').stdout.splitlines()]
    assert [(row['text'], row['project']) for row in rows] == [('after the move', '/new')]


def test_a_missing_source_is_reported_not_silently_empty(tmp_path):
    result = run_codex_search(tmp_path / 'absent', 'anything')
    assert result.stderr.strip() == f"0 match(es) in 0 Codex transcript(s); not found, so not searched: {tmp_path / 'absent'}"
