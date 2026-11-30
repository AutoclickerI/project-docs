"""Artifact evidence distinguishes local links from what a saved revision contains."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/artifact_status.py'
spec = importlib.util.spec_from_file_location('artifact_status', SCRIPT)
artifact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(artifact)


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    root = tmp_path / 'repo'
    root.mkdir()
    git(root, 'init', '-q')
    git(root, 'config', 'user.name', 'Test')
    git(root, 'config', 'user.email', 'test@example.com')
    git(root, 'config', 'core.hooksPath', os.devnull)
    (root / 'docs').mkdir()
    (root / 'docs/readme.md').write_text('[Roadmap](roadmap.md)\n')
    (root / '.gitignore').write_text('*.pdf\nroadmap.md\n!keep.pdf\n')
    git(root, 'add', '.')
    git(root, 'commit', '-qm', 'initial')
    git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    return root


def report(repo, *names, ref='origin/main'):
    return artifact.artifact_status(repo, names, ref)


def cli(repo, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(repo), *map(str, args)],
                          capture_output=True, text=True)


def test_local_link_passes_but_ignored_artifact_is_absent_from_revision(repo):
    target = repo / 'docs/roadmap.md'
    target.write_text('local-only roadmap')
    checker_spec = importlib.util.spec_from_file_location('artifact_docs_checker', SCRIPT.with_name('check_docs.py'))
    checker = importlib.util.module_from_spec(checker_spec)
    checker_spec.loader.exec_module(checker)
    checks = checker.Report()
    source = repo / 'docs/readme.md'
    checker.check_links(repo, checks, {source: source.read_text()})
    assert checks.items == []  # Existing local-link check has no publication evidence.
    result = cli(repo, 'docs/roadmap.md', '--ref', 'origin/main')
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    row = data['files'][0]
    assert row['local']['kind'] == 'file'
    assert row['index'] == [] and row['head'] is None and row['ref'] is None
    assert row['ignored_by']['pattern'] == 'roadmap.md'
    assert 'online access and sharing are unverified' in data['evidence']
    assert 'local-only roadmap' not in result.stdout


def test_content_changes_staged_changes_and_cached_ref_are_distinct(repo):
    name = 'docs/슬라이드 [final].md'
    path = repo / name
    path.write_text('old')
    git(repo, 'add', name)
    git(repo, 'commit', '-qm', 'local commit only')
    first = report(repo, name)['files'][0]
    assert first['index'][0]['content_matches_local'] is True
    assert first['head']['content_matches_local'] is True
    assert first['ref'] is None
    path.write_text('staged')
    git(repo, 'add', name)
    path.write_text('working')
    row = report(repo, name)['files'][0]
    assert row['index'][0]['content_matches_local'] is False
    assert row['head']['content_matches_local'] is False
    assert row['head']['oid'] != row['index'][0]['oid'] != row['local']['oid']


def test_missing_file_can_exist_in_head_and_ref(repo):
    (repo / 'docs/readme.md').unlink()
    row = report(repo, 'docs/readme.md')['files'][0]
    assert row['local'] == {'kind': 'missing'}
    assert row['head']['oid'] == row['ref']['oid'] == row['index'][0]['oid']
    assert row['head']['content_matches_local'] is None
    assert cli(repo, 'docs/readme.md').returncode == 0


def test_index_only_artifact_and_unborn_head_are_valid(repo):
    git(repo, 'checkout', '--orphan', 'new')
    name = 'docs/staged.md'
    (repo / name).write_text('staged only')
    git(repo, 'add', name)
    data = report(repo, name)
    assert data['head_commit'] is None
    row = data['files'][0]
    assert row['index'][0]['content_matches_local'] is True
    assert row['head'] is None and row['ref'] is None


def test_symlinks_compare_link_text_without_following_target(repo, tmp_path):
    outside = tmp_path / 'private'
    outside.write_text('do not read this content')
    link = repo / 'docs/link'
    link.symlink_to(outside)
    git(repo, 'add', 'docs/link')
    git(repo, 'commit', '-qm', 'link')
    row = report(repo, 'docs/link')['files'][0]
    assert row['local']['kind'] == 'symlink'
    assert row['head']['mode'] == '120000'
    assert row['head']['content_matches_local'] is True
    outside.write_text('changed target')
    assert report(repo, 'docs/link')['files'][0] == row
    (repo / 'linked-dir').symlink_to(tmp_path, target_is_directory=True)
    assert report(repo, 'linked-dir/private')['files'][0]['local'] == {'kind': 'symlink ancestor'}


def test_literal_names_negative_ignore_and_directories_are_not_traversed(repo):
    (repo / 'docs/keep.pdf').write_bytes(b'rendered')
    (repo / 'docs/[slide].md').write_text('source')
    git(repo, 'add', 'docs/[slide].md')
    result = report(repo, 'docs/keep.pdf', 'docs/[slide].md', 'docs', 'docs/no-such-file')
    kept, literal, directory, missing = result['files']
    assert kept['ignored_by'] is None
    assert len(literal['index']) == 1
    assert directory['local'] == {'kind': 'directory'} and directory['index'] == []
    assert directory['head']['kind'] == 'tree'
    assert missing['local']['kind'] == 'missing' and missing['head'] is None


@pytest.mark.parametrize('args, expected', [
    (['docs/readme.md', '--ref', 'not-a-ref'], 'Needed a single revision'),
    (['../outside'], 'outside repository'),
])
def test_invalid_inputs_fail_visibly_without_partial_report(repo, args, expected):
    result = cli(repo, *args)
    assert result.returncode == 1
    assert result.stdout == ''
    assert expected in result.stderr


def test_invalid_repo_fails_visibly(tmp_path):
    result = cli(tmp_path, 'missing')
    assert result.returncode == 1
    assert 'not a git repository' in result.stderr


def test_content_comparison_does_not_execute_git_clean_filters(repo, tmp_path):
    marker = tmp_path / 'filter-was-run'
    (repo / '.gitattributes').write_text('docs/readme.md filter=probe\n')
    git(repo, 'config', 'filter.probe.clean', f'touch {marker}')
    row = report(repo, 'docs/readme.md')['files'][0]
    assert row['head']['content_matches_local'] is True
    assert not marker.exists()


def test_explicit_repo_and_paths_are_not_redirected_by_git_environment(repo, tmp_path, monkeypatch):
    other = tmp_path / 'other'
    other.mkdir()
    git(other, 'init', '-q')
    monkeypatch.setenv('GIT_DIR', str(other / '.git'))
    monkeypatch.setenv('GIT_WORK_TREE', str(other))
    monkeypatch.setenv('GIT_INDEX_FILE', str(tmp_path / 'absent-index'))
    monkeypatch.setenv('GIT_LITERAL_PATHSPECS', '1')
    monkeypatch.setenv('GIT_GLOB_PATHSPECS', '1')
    row = report(repo, 'docs/readme.md')['files'][0]
    assert row['head']['content_matches_local'] is True
    assert row['index'][0]['content_matches_local'] is True
    assert row['ref']['content_matches_local'] is True


def test_repository_root_reports_tree_without_traversing(repo):
    row = report(repo, '.')['files'][0]
    assert row['path'] == '.' and row['local'] == {'kind': 'directory'}
    assert row['index'] == [] and row['ignored_by'] is None
    assert row['head']['kind'] == 'tree' and row['head']['oid'] == git(repo, 'rev-parse', 'HEAD^{tree}')
