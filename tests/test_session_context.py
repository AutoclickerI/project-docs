"""Source-anchored context retains the decisions and tool evidence around a correction."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/session_context.py'


def transcript(tmp_path, records, name='session.jsonl'):
    path = tmp_path / name
    path.write_text('\n'.join(json.dumps(record, ensure_ascii=False) for record in records) + '\n', encoding='utf-8')
    return path


def run(source, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(source), *args],
                          capture_output=True, text=True)


def test_full_jsonl_retains_exact_records_source_and_provenance_without_later_outcome(tmp_path):
    records = [
        dict(type='assistant', uuid='read', parentUuid='earlier', isSidechain=True,
             message=dict(role='assistant', content=[dict(type='tool_use', name='Read', input={'file_path': '/자료.md'})])),
        dict(type='user', parentUuid='read', origin=dict(kind='tool'), metadata={'injected': True},
             message=dict(role='user', content=[dict(type='tool_result', content='always preserve every record')])),
        dict(type='assistant', parent_uuid='read', message=dict(role='assistant', content='보존하겠습니다.\nExact text.')),
        dict(type='user', origin=dict(kind='human'), message=dict(role='user', content='That is stale.')),
        dict(type='assistant', message=dict(role='assistant', content='later outcome should not leak')),
    ]
    path = transcript(tmp_path, records, name='session:콜론.jsonl')
    result = run(f'{path}:4', '--format', 'jsonl', '--max-chars', '0')
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row['record'] for row in rows] == records[:4]
    assert [row['source'] for row in rows] == [f'{path}:{number}' for number in range(1, 5)]
    assert [row['anchor'] for row in rows] == [False, False, False, True]
    assert rows[1]['role'] == 'user'
    assert rows[1]['provenance']['record']['origin'] == {'kind': 'tool'}
    assert rows[2]['provenance']['record']['parent_uuid'] == 'read'
    assert 'no ancestry or authorship inference' in result.stderr
    assert 'owner' not in result.stdout


def test_codex_payload_tool_inputs_results_and_metadata_are_displayed_but_never_run(tmp_path):
    marker = tmp_path / 'must-not-exist'
    records = [
        dict(type='response_item', payload=dict(type='function_call', name='exec_command',
             arguments=json.dumps({'cmd': f'touch {marker}'})), metadata={'inherited_user_message': True}),
        dict(type='response_item', payload=dict(type='function_call_output', output='error from preceding tool')),
        dict(type='response_item', payload=dict(type='message', role='user', content=[
             dict(type='input_text', text='injected notice')],
             internal_chat_message_metadata_passthrough=dict(content_item_kinds=['untrusted.text']))),
    ]
    path = transcript(tmp_path, records)
    result = run(f'{path}:2', '--before', '1', '--after', '1', '--max-chars', '0')
    assert result.returncode == 0, result.stderr
    assert 'exec_command' in result.stdout
    assert str(marker) in result.stdout
    assert 'error from preceding tool' in result.stdout
    assert 'untrusted.text' in result.stdout
    assert '"role": "user"' in result.stdout
    assert not marker.exists()


@pytest.mark.parametrize('limit', [1, 9, 80])
def test_truncated_jsonl_is_explicit_and_keeps_provenance(tmp_path, limit):
    record = dict(type='assistant', origin=dict(kind='model'), parentUuid='p',
                  message=dict(role='assistant', content='BEGIN ' + '큰' * 100 + ' END'))
    path = transcript(tmp_path, [record])
    result = run(f'{path}:1', '--format', 'jsonl', '--max-chars', str(limit))
    assert result.returncode == 0
    row = json.loads(result.stdout)
    assert 'record' not in row
    assert '[...cut...]' in row['record_excerpt']
    original = json.dumps(record, ensure_ascii=False, separators=(',', ':'))
    assert row['omitted_characters'] == len(original) - limit
    assert row['provenance']['record'] == {'origin': {'kind': 'model'}, 'parentUuid': 'p'}


def test_text_clipping_marks_omitted_characters(tmp_path):
    path = transcript(tmp_path, [dict(type='assistant', message=dict(role='assistant', content='x' * 50))])
    result = run(f'{path}:1', '--max-chars', '8')
    assert result.returncode == 0
    assert '[...cut...]' in result.stdout
    assert 'record body characters omitted]' in result.stdout


@pytest.mark.parametrize('bad', ['{broken', '', 'null', '[]', '"string"'])
def test_invalid_selected_record_names_exact_source_and_fails_without_partial_output(tmp_path, bad):
    path = tmp_path / 'session.jsonl'
    path.write_text(json.dumps({'type': 'assistant'}) + '\n' + bad + '\n')
    result = run(f'{path}:2', '--format', 'jsonl')
    assert result.returncode == 1
    assert f'{path}:2:' in result.stderr
    assert result.stdout == ''


def test_malformed_json_and_bytes_outside_window_do_not_hide_selected_evidence(tmp_path):
    path = tmp_path / 'session.jsonl'
    path.write_bytes(b'\xff\n{broken\n{"type":"assistant","message":{"role":"assistant","content":"selected"}}\n{broken\n')
    result = run(f'{path}:3', '--before', '0', '--format', 'jsonl', '--max-chars', '0')
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['record']['message']['content'] == 'selected'


def test_selected_invalid_utf8_reports_the_source_line(tmp_path):
    path = tmp_path / 'session.jsonl'
    path.write_bytes(b'{"type":"assistant"}\n\xff\n')
    result = run(f'{path}:2', '--before', '0')
    assert result.returncode == 1
    assert f'{path}:2: invalid JSONL record:' in result.stderr
    assert result.stdout == ''


def test_final_record_needs_no_trailing_newline(tmp_path):
    path = tmp_path / 'session.jsonl'
    record = dict(type='assistant', message=dict(role='assistant', content='last record'))
    path.write_text(json.dumps(record))
    result = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '0')
    assert result.returncode == 0
    assert json.loads(result.stdout)['record'] == record


def test_anchor_beyond_eof_is_an_error_but_after_clips_at_eof(tmp_path):
    path = transcript(tmp_path, [dict(type='user'), dict(type='assistant')])
    result = run(f'{path}:3')
    assert result.returncode == 1
    assert 'anchor is beyond EOF (2 physical lines)' in result.stderr
    assert result.stdout == ''
    result = run(f'{path}:2', '--after', '100', '--before', '100', '--format', 'jsonl')
    assert result.returncode == 0
    assert len(result.stdout.splitlines()) == 2


@pytest.mark.parametrize('receipt', ['no-colon', ':1', 'file:0', 'file:-1', 'file:one', 'file:'])
def test_invalid_receipts_fail_at_cli_boundary(receipt):
    result = run(receipt)
    assert result.returncode == 2
    assert 'positive line number' in result.stderr


@pytest.mark.parametrize('option', ['--before', '--after', '--max-chars'])
def test_negative_window_or_limit_is_rejected(tmp_path, option):
    path = transcript(tmp_path, [dict(type='assistant')])
    result = run(f'{path}:1', option, '-1')
    assert result.returncode == 2
    assert 'must be nonnegative' in result.stderr


def test_missing_file_is_a_reported_error(tmp_path):
    result = run(f'{tmp_path / "missing"}:1')
    assert result.returncode == 1
    assert 'session context failed:' in result.stderr
    assert result.stdout == ''


@pytest.mark.parametrize('output_format', ['text', 'jsonl'])
def test_escaped_lone_surrogates_remain_exact_json_data(tmp_path, output_format):
    path = tmp_path / 'session.jsonl'
    path.write_bytes(b'{"type":"assistant","metadata":{"source":"\\ud800"},'
                     b'"message":{"role":"assistant","content":"\\udfff \\ud55c\\uae00"}}\n')
    result = run(f'{path}:1', '--format', output_format, '--max-chars', '0')
    assert result.returncode == 0, result.stderr
    assert '\\ud800' in result.stdout
    assert '\\udfff' in result.stdout
    assert '한글' in result.stdout
    if output_format == 'jsonl':
        row = json.loads(result.stdout)
        assert row['record'] == json.loads(path.read_bytes())
        assert row['provenance']['record']['metadata']['source'] == '\ud800'


def test_physical_neighbors_include_interleaved_branches_without_resolving_ancestry(tmp_path):
    records = [
        dict(type='assistant', uuid='parent', parentUuid='unavailable'),
        dict(type='assistant', uuid='sibling', parentUuid='different-parent', isSidechain=True),
        dict(type='user', uuid='anchor', parentUuid='parent'),
    ]
    path = transcript(tmp_path, records)
    result = run(f'{path}:3', '--before', '1', '--format', 'jsonl', '--max-chars', '0')
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row['record'] for row in rows] == records[1:]
    assert [row['source'] for row in rows] == [f'{path}:2', f'{path}:3']
    assert 'no ancestry or authorship inference' in result.stderr


def compressed(path):
    if not shutil.which('zstd'):
        pytest.skip('zstd not installed')
    archive = path.with_name(path.name + '.zst')
    archive.write_bytes(subprocess.run(['zstd', '-q', '-c', '--', str(path)], capture_output=True, check=True).stdout)
    return archive


def test_archive_receipt_shows_the_same_records_as_the_plain_transcript(tmp_path):
    records = [dict(type='user', origin=dict(kind='human'), message=dict(role='user', content=f'message {n}'))
               for n in range(1, 40)]
    path = transcript(tmp_path, records)
    archive = compressed(path)
    plain = run(f'{path}:30', '--before', '3', '--after', '2', '--format', 'jsonl', '--max-chars', '0')
    packed = run(f'{archive}:30', '--before', '3', '--after', '2', '--format', 'jsonl', '--max-chars', '0')
    assert plain.returncode == packed.returncode == 0, packed.stderr
    assert packed.stdout == plain.stdout.replace(str(path), str(archive))
    assert [json.loads(line)['record'] for line in packed.stdout.splitlines()] == records[26:32]


def test_unreadable_archive_is_a_reported_error(tmp_path):
    archive = tmp_path / 'session.jsonl.zst'
    archive.write_bytes(b'not a zstd frame')
    result = run(f'{archive}:1')
    assert result.returncode == 1
    assert f'cannot decompress transcript {archive}' in result.stderr
    assert result.stdout == ''


def test_omit_media_nested_native_shapes_preserves_text_inputs_and_original(tmp_path):
    import copy
    import importlib.util
    spec = importlib.util.spec_from_file_location('session_context', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    owner_text = 'data:image/png;base64,OWNER says {"type":"image","data":"keep"}'
    record = dict(type='user', uuid='receipt', source={'data': 'provenance'}, message=dict(
        role='user', content=[
            dict(type='text', text=owner_text),
            dict(type='tool_result', content=[
                dict(type='text', text='image evidence caption'),
                dict(type='image', source=dict(type='base64', data='PNG', media_type='image/png')),
                dict(type='image', file=dict(base64='FILE', type='image/png', dimensions=[2, 3])),
                dict(type='input_image', image_url='data:image/png;base64,CODEX', detail='high'),
                dict(type='input_audio', input_audio=dict(data='SOUND', format='wav')),
            ]),
            dict(type='tool_use', input={'type': 'image', 'source': {'data': 'exact tool input'}}),
        ]))
    original = copy.deepcopy(record)
    transformed = module.omit_media(record)
    assert record == original
    blocks = transformed['message']['content']
    assert blocks[0]['text'] == owner_text
    assert blocks[2] == record['message']['content'][2]
    assert transformed['source'] == record['source']
    media = blocks[1]['content']
    assert media[0]['text'] == 'image evidence caption'
    assert media[1]['source']['data'] == {'omitted_media': True, 'characters': 3}
    assert media[1]['source']['media_type'] == 'image/png'
    assert media[2]['file']['base64']['characters'] == 4
    assert media[2]['file']['dimensions'] == [2, 3]
    assert media[3]['image_url']['omitted_media'] is True
    assert media[3]['detail'] == 'high'
    assert media[4]['input_audio']['data']['characters'] == 5
    path = transcript(tmp_path, [record])
    plain = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '0')
    omitted = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '0', '--omit-media')
    assert plain.returncode == omitted.returncode == 0
    assert json.loads(plain.stdout)['record'] == original
    row = json.loads(omitted.stdout)
    assert row['record'] == transformed
    assert row['source'] == f'{path}:1' and row['anchor'] is True
    assert row['provenance']['record'] == {'uuid': 'receipt', 'source': {'data': 'provenance'}}


def test_omit_media_clips_transformed_body_without_losing_receipts(tmp_path):
    record = dict(type='response_item', metadata={'source': 'native'}, payload=dict(
        type='message', role='user', content=[dict(type='input_image', image_url='data:image/png;base64,' + 'a' * 1000),
                                            dict(type='input_text', text='keep this evidence')]))
    path = transcript(tmp_path, [record])
    full = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '0', '--omit-media')
    cut = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '40', '--omit-media')
    full_row, cut_row = json.loads(full.stdout), json.loads(cut.stdout)
    transformed = json.dumps(full_row['record'], ensure_ascii=False, separators=(',', ':'))
    assert cut_row['omitted_characters'] == len(transformed) - 40
    assert 'record' not in cut_row
    assert cut_row['source'] == full_row['source'] == f'{path}:1'
    assert cut_row['provenance'] == full_row['provenance'] == {'record': {'metadata': {'source': 'native'}}}


def test_omit_media_retains_external_locations_metadata_and_arbitrary_type_values(tmp_path):
    record = dict(type='user', message=dict(role='user', content=[
        dict(type='input_image', image_url='https://example.org/evidence.png',
             metadata={'url': 'data:text/plain,keep metadata'}),
        dict(type='image', source={'type': 'url', 'url': 'file:///evidence/photo.png'}),
        dict(type='audio_url', audio_url='https://example.org/recording.wav'),
        dict(type='image_url', image_url={'url': 'data:image/png;base64,INLINE', 'detail': 'high'}),
        dict(type={'unexpected': ['valid', 'JSON']}, content='keep structured type'),
        dict(type=['also', 'valid'], url='data:text/plain,ordinary field'),
    ]))
    path = transcript(tmp_path, [record])
    result = run(f'{path}:1', '--format', 'jsonl', '--max-chars', '0', '--omit-media')
    assert result.returncode == 0, result.stderr
    content = json.loads(result.stdout)['record']['message']['content']
    original = record['message']['content']
    assert content[:3] == original[:3]
    assert content[3]['image_url']['url'] == {'omitted_media': True, 'characters': 28}
    assert content[3]['image_url']['detail'] == 'high'
    assert content[4:] == original[4:]
