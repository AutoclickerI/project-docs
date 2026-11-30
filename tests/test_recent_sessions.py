"""Project state is found across clients without interpreting it as live status."""
import json
import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/recent_sessions.py'


def record(role, text, stamp='2026-10-31T08:00:00Z'):
    kinds = {'content_item_kinds': ['user.text']} if role == 'user' else {}
    return dict(type='response_item', timestamp=stamp, payload=dict(type='message', role=role,
        content=[dict(type='input_text' if role == 'user' else 'output_text', text=text)],
        internal_chat_message_metadata_passthrough=kinds))


def codex(root, name, cwd, rows, **meta):
    root.mkdir(parents=True, exist_ok=True)
    path = root / f'rollout-{name}.jsonl'
    header = dict(type='session_meta', payload=dict(cwd=str(cwd), originator='Codex Desktop', **meta))
    path.write_text('\n'.join(json.dumps(row) for row in [header, *rows]))
    return path


def run(tmp_path, project, *args):
    claude, codex_root = tmp_path / 'claude', tmp_path / 'codex'
    claude.mkdir(exist_ok=True)
    codex_root.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, str(SCRIPT), '--project', str(project), '--claude-root', str(claude),
        '--codex-root', str(codex_root), '--format', 'jsonl', *args], capture_output=True, text=True)


def test_parent_cwd_codex_state_and_child_claude_state_are_found_without_sibling(tmp_path):
    project = tmp_path / 'lecture' / 'IC_design'
    source = codex(tmp_path / 'codex', 'goal', project.parent, [record('user', 'finish design'),
        record('assistant', 'simulation has saved evidence')])
    codex(tmp_path / 'codex', 'sibling', project.with_name('IC_design_other'), [record('user', 'unrelated')])
    folder = tmp_path / 'claude' / 'project'
    folder.mkdir(parents=True)
    claude_source = folder / 'session.jsonl'
    claude_source.write_text(json.dumps(dict(type='user', cwd=str(project / 'report2_final'),
        timestamp='2026-10-31T09:00:00Z', origin=dict(kind='human'), message=dict(content='review tomorrow'))) + '\n' +
        json.dumps(dict(type='assistant', timestamp='2026-10-31T09:01:00Z', message=dict(content=[
            dict(type='thinking', thinking='private reasoning'), dict(type='tool_use', name='Bash', input={'command': 'touch forbidden'}),
            dict(type='text', text='draft remains unverified')]))))
    result = run(tmp_path, project)
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(rows) == 2
    assert rows[0]['match'] == 'descendant'
    assert rows[0]['assistant']['source'] == f'{claude_source}:2'
    assert rows[0]['assistant']['text'] == 'draft remains unverified'
    assert rows[1]['match'] == 'ancestor'
    assert rows[1]['assistant']['source'] == f'{source}:3'
    assert rows[1]['owner']['text'] == 'finish design'
    assert 'not live status' in result.stderr
    assert 'archives and SQLite are not scanned' in result.stderr
    assert not (tmp_path / 'forbidden').exists()


def test_automatic_and_inherited_prompts_do_not_replace_owner_direction(tmp_path):
    project = tmp_path / 'repo'
    inherited = record('user', 'parent copied text', '2026-10-31T10:00:00Z')
    inherited['metadata'] = dict(inherited_user_message=True)
    codex(tmp_path / 'codex', 'one', project, [record('user', 'real direction'), inherited,
        record('user', 'continue your work [auto-resume after rate limit]', '2026-10-31T11:00:00Z'),
        record('assistant', 'reported result', '2026-10-31T09:00:00Z')])
    # Source dict marks a fork/subagent, even if its originator resembles an interactive session.
    codex(tmp_path / 'codex', 'fork', project, [record('user', 'fork task')], source={'subagent': 'thread_spawn'})
    driven = codex(tmp_path / 'codex', 'driven', project, [record('user', 'agent-written task')])
    driven.write_text(driven.read_text().replace('Codex Desktop', 'Claude Code'))
    result = run(tmp_path, project)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert result.returncode == 0
    assert len(rows) == 1
    assert rows[0]['owner']['text'] == 'real direction'


def test_truncation_and_parse_errors_are_explicit_and_keep_valid_evidence(tmp_path):
    project = tmp_path / 'repo'
    path = codex(tmp_path / 'codex', 'one', project, [record('user', 'start direction END'),
        record('assistant', 'start implementation END')])
    path.write_text(path.read_text() + '\n{broken\n')
    result = run(tmp_path, project, '--width', '8')
    assert result.returncode == 1
    row = json.loads(result.stdout)
    assert row['assistant']['text'] == 'star\n[...cut...]\n END'
    assert row['assistant']['omitted_characters'] == len('start implementation END') - 8
    assert f'{path}:4:' in result.stderr
    assert '1 read/parse errors' in result.stderr


def test_time_order_is_by_utc_and_max_sessions_reports_omissions(tmp_path):
    project = tmp_path / 'repo'
    codex(tmp_path / 'codex', 'late', project, [record('user', 'later instant', '2026-10-31T03:00:00-05:00')])
    codex(tmp_path / 'codex', 'early', project, [record('user', 'earlier instant', '2026-10-31T08:30:00+01:00')])
    result = run(tmp_path, project, '--max-sessions', '1')
    assert result.returncode == 0
    assert json.loads(result.stdout)['owner']['text'] == 'later instant'
    assert '2 matching sessions, 1 shown' in result.stderr


def test_specific_project_sessions_precede_generic_ancestors(tmp_path):
    project = tmp_path / 'lecture' / 'IC_design'
    codex(tmp_path / 'codex', 'specific', project, [record('user', 'project')])
    codex(tmp_path / 'codex', 'near-parent', project.parent, [record('user', 'near parent')])
    codex(tmp_path / 'codex', 'root', tmp_path, [record('user', 'broad newer task', '2026-11-01T08:00:00Z')])
    result = run(tmp_path, project)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row['owner']['text'] for row in rows] == ['project', 'near parent', 'broad newer task']


def test_codex_question_reply_retains_attribution_and_bad_shape_does_not_abort(tmp_path):
    project = tmp_path / 'repo'
    reply = '<send_user_message_question_reply>' + json.dumps([
        dict(question='Agent-proposed threshold 0.02?', answer='No threshold')]) + '</send_user_message_question_reply>'
    malformed = record('assistant', 'bad metadata')
    malformed['metadata'] = ['invalid']
    source = codex(tmp_path / 'codex', 'one', project, [record('user', reply), malformed,
        dict(type='assistant', message=['invalid']), record('assistant', 'valid evidence')])
    result = run(tmp_path, project)
    assert result.returncode == 1
    row = json.loads(result.stdout)
    assert row['owner']['question_answers'] == [dict(agent_question='Agent-proposed threshold 0.02?', owner_answer='No threshold')]
    assert row['owner']['text'].startswith('(question-tool answers)')
    assert row['assistant']['text'] == 'valid evidence'
    assert f'{source}:3: malformed message' in result.stderr


def test_missing_client_root_is_an_explicit_coverage_error(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), '--project', str(tmp_path),
        '--claude-root', str(tmp_path / 'missing-claude'), '--codex-root', str(tmp_path / 'missing-codex')],
        capture_output=True, text=True)
    assert result.returncode == 1
    assert '2 read/parse errors' in result.stderr
    assert 'transcript root is missing' in result.stderr


def test_claude_cwd_changes_do_not_hide_project_or_relabel_unrelated_work(tmp_path):
    project = tmp_path / 'target'
    folder = tmp_path / 'claude' / 'session'
    folder.mkdir(parents=True)
    path = folder / 'one.jsonl'
    path.write_text('\n'.join(json.dumps(row) for row in [
        dict(type='user', cwd=str(tmp_path / 'other'), timestamp='2026-10-31T01:00:00Z',
             origin=dict(kind='human'), message=dict(content='other task')),
        dict(type='user', cwd=str(project), timestamp='2026-10-31T02:00:00Z',
             origin=dict(kind='human'), message=dict(content='target direction')),
        dict(type='assistant', timestamp='2026-10-31T02:01:00Z', message=dict(content='target evidence')),
        dict(type='assistant', cwd=str(tmp_path / 'other'), timestamp='2026-10-31T03:00:00Z',
             message=dict(content='unrelated later result'))]))
    result = run(tmp_path, project)
    row = json.loads(result.stdout)
    assert row['project'] == str(project)
    assert row['owner']['text'] == 'target direction'
    assert row['assistant']['text'] == 'target evidence'
    assert row['assistant']['source'] == f'{path}:3'


def test_codex_turn_context_can_enter_and_leave_target_without_relabeling_text(tmp_path):
    project = tmp_path / 'target'
    path = codex(tmp_path / 'codex', 'moves', tmp_path / 'other', [record('user', 'original direction'),
        dict(type='turn_context', payload=dict(cwd=str(project))),
        record('assistant', 'target state'),
        dict(type='turn_context', payload=dict(cwd=str(tmp_path / 'other'))),
        record('assistant', 'unrelated state', '2026-10-31T09:00:00Z'),
        dict(type='turn_context', payload=['invalid'])])
    result = run(tmp_path, project)
    assert result.returncode == 1
    row = json.loads(result.stdout)
    assert row['project'] == str(project)
    assert 'owner' not in row
    assert row['assistant']['text'] == 'target state'
    assert row['assistant']['source'] == f'{path}:4'
    assert row['assistant']['project'] == str(project)
    assert f'{path}:7: malformed turn_context payload' in result.stderr
