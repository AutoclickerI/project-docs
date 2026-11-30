#!/usr/bin/env python3
"""Local evidence about selected files: checkout, Git index, HEAD and an optional cached ref.

Missing, ignored and unpublished files are information, not failures. No fetch,
publishing or accessibility check is performed, and no file content is printed.
"""
import argparse
from functools import cache
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


@cache
def local_git_environment():
    result = subprocess.run(['git', 'rev-parse', '--local-env-vars'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(os.fsdecode(result.stderr).strip() or 'git environment lookup failed')
    return set(os.fsdecode(result.stdout).split()) | {
        'GIT_LITERAL_PATHSPECS', 'GIT_GLOB_PATHSPECS', 'GIT_NOGLOB_PATHSPECS', 'GIT_ICASE_PATHSPECS'}


def git(repo, *args, allowed=(0,), data=None):
    env = {key: value for key, value in os.environ.items() if key not in local_git_environment()}
    result = subprocess.run(['git', '-C', str(repo), *args], input=data,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(env, GIT_OPTIONAL_LOCKS='0', LC_ALL='C'))
    if result.returncode not in allowed:
        raise ValueError(os.fsdecode(result.stderr).strip() or f'git {args[0]} failed ({result.returncode})')
    return result


def commit(repo, ref):
    return os.fsdecode(git(repo, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').stdout).strip()


def head_commit(repo):
    symbolic = git(repo, 'symbolic-ref', '-q', 'HEAD', allowed=(0, 1))
    if symbolic.returncode == 0:
        name = os.fsdecode(symbolic.stdout).strip()
        if git(repo, 'show-ref', '--verify', '--quiet', name, allowed=(0, 1)).returncode == 1:
            return None  # An unborn branch is valid local evidence.
    return commit(repo, 'HEAD')


def tree_entry(repo, revision, name, local_oid):
    if revision is None:
        return None
    if name == '.':
        oid = os.fsdecode(git(repo, 'rev-parse', revision + '^{tree}').stdout).strip()
        return dict(mode='040000', kind='tree', oid=oid, content_matches_local=None)
    for row in git(repo, 'ls-tree', '-z', revision, '--', ':(literal)' + name).stdout.split(b'\0'):
        if not row:
            continue
        metadata, path = row.split(b'\t', 1)
        if os.fsdecode(path) == name:
            mode, kind, oid = os.fsdecode(metadata).split()
            return dict(mode=mode, kind=kind, oid=oid,
                        content_matches_local=(oid == local_oid) if local_oid and kind == 'blob' else None)
    return None


def local_file(repo, name):
    path = repo / name
    # A symlink parent is not the selected checkout entry; do not follow it.
    for parent in path.parents:
        if parent == repo:
            break
        if parent.is_symlink():
            return {'kind': 'symlink ancestor'}, None
    try:
        mode = path.lstat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return {'kind': 'missing'}, None
    if stat.S_ISLNK(mode):
        kind, data = 'symlink', os.fsencode(os.readlink(path))
    elif stat.S_ISREG(mode):
        kind, data = 'file', path.read_bytes()
    else:
        return {'kind': 'directory' if stat.S_ISDIR(mode) else 'special file'}, None
    oid = os.fsdecode(git(repo, 'hash-object', '--no-filters', '--stdin', data=data).stdout).strip()
    return {'kind': kind, 'oid': oid}, oid


def artifact_status(repo, paths, ref=None):
    repo = Path(os.fsdecode(git(repo, 'rev-parse', '--show-toplevel').stdout).rstrip('\n'))
    head = head_commit(repo)
    selected = commit(repo, ref) if ref is not None else None
    rows = []
    for value in paths:
        # Normalize dot segments without dereferencing symlinks in a Git filename.
        path = Path(os.path.abspath(repo / value))
        try:
            name = str(path.relative_to(repo))
        except ValueError:
            raise ValueError(f'path is outside repository: {value}') from None
        local, oid = local_file(repo, name)
        indexed = []
        for row in git(repo, 'ls-files', '--stage', '-z', '--', ':(literal)' + name).stdout.split(b'\0'):
            if not row:
                continue
            metadata, entry_name = row.split(b'\t', 1)
            if os.fsdecode(entry_name) == name:
                mode, entry_oid, stage = os.fsdecode(metadata).split()
                indexed.append(dict(mode=mode, oid=entry_oid, stage=int(stage),
                                    content_matches_local=(entry_oid == oid) if oid else None))
        ignored = None
        if (name != '.' and not indexed and local['kind'] != 'symlink ancestor'
                and git(repo, 'check-ignore', '-q', '--', name, allowed=(0, 1)).returncode == 0):
            fields = git(repo, 'check-ignore', '-v', '-z', '--stdin',
                         data=os.fsencode(name) + b'\0').stdout.split(b'\0')
            ignored = dict(zip(('source', 'line', 'pattern'), map(os.fsdecode, fields[:3])))
        row = dict(path=name, local=local, index=indexed, ignored_by=ignored,
                   head=tree_entry(repo, head, name, oid))
        if ref is not None:
            row['ref'] = tree_entry(repo, selected, name, oid)
        rows.append(row)
    return dict(repo=str(repo), head_commit=head, ref=ref, ref_commit=selected, files=rows,
                evidence='Local checkout and cached Git objects only; online access and sharing are unverified. '
                         'Content comparisons use raw bytes, without Git clean filters; Git modes are reported separately.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo')
    parser.add_argument('paths', nargs='+', help='exact paths relative to REPO, or absolute paths inside it; directories are not traversed')
    parser.add_argument('--ref', help='local revision to inspect, e.g. origin/main (no fetch)')
    args = parser.parse_args(argv)
    try:
        result = artifact_status(args.repo, args.paths, args.ref)
    except (OSError, ValueError) as exc:
        print(f'artifact status failed: {exc}', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
