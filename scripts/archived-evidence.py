#!/usr/bin/env python3
"""Read or export historical evidence published under the A′ project name from the pinned Git catalogue."""
import argparse
from functools import cache
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = 'a09d5e1035783722737badddf0015030fe099c98'
ORIGINAL_CATALOGUE = '9c8a501be1f44e82d11aa3a0c33bba244680e89d'
OBJECT_ID = re.compile(r'[a-f0-9]{40}')
ALIAS = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')


class Entry(NamedTuple):
    """Identify one original Git object found at the pinned handoff revision. name is
    its original tree entry, kind distinguishes a blob from a tree, and oid addresses
    the exact content to read or export through the catalogue.
    """
    name: str
    kind: str
    oid: str


def git_command(*args):
    """Select this repository and refuse Git environment or object replacement."""
    return ['git', '--no-replace-objects', '-C', str(ROOT), *args]


def git_environment():
    return {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}


def git_bytes(*args):
    return subprocess.check_output(git_command(*args), env=git_environment(), stderr=subprocess.PIPE)


@cache
def tree_entries(revision):
    """Read the original basenames and object identities directly from Git."""
    if not OBJECT_ID.fullmatch(revision):
        raise ValueError('expected a full historical commit ID')
    result = {}
    for record in git_bytes('ls-tree', '-z', revision + ':handoff').split(b'\0'):
        if record:
            fields, filename = record.split(b'\t', 1)
            mode, kind, oid = fields.decode().split()
            if mode in ('040000', '100644', '100755'):
                name = os.fsdecode(filename)
                result[name] = Entry(name, kind, oid)
    return result


@cache
def catalogue():
    """Bind each neutral alias to a unique top-level object in the snapshot."""
    data = json.loads((ROOT / 'handoff/archive-index.json').read_bytes())
    pinned = json.loads(git_bytes('show', ORIGINAL_CATALOGUE + ':handoff/archive-index.json'))
    if data['revision'] != SNAPSHOT or pinned['revision'] != SNAPSHOT:
        raise ValueError('archive revision mismatch')
    if any(data['entries'].get(alias) != item for alias, item in pinned['entries'].items()):
        raise ValueError('original archive alias changed or missing')
    originals = {}
    for item in tree_entries(SNAPSHOT).values():
        originals.setdefault((item.kind, item.oid), []).append(item)
    result = {}
    seen = set()
    for alias, item in data['entries'].items():
        matches = originals.get((item['type'], item['object']), [])
        if not ALIAS.fullmatch(alias) or len(matches) != 1 or matches[0].name in seen:
            raise ValueError('unbound or duplicate archive alias: ' + alias)
        result[alias] = matches[0]
        seen.add(matches[0].name)
    return result


def entry(packet, revision=SNAPSHOT):
    """Resolve a neutral alias in the catalogue or a caller-pinned older commit."""
    original = catalogue()[packet]
    if revision == SNAPSHOT:
        return original
    historical = tree_entries(revision).get(original.name)
    if historical is None or historical.kind != original.kind:
        raise ValueError('archive alias missing from historical revision: ' + packet)
    return historical


def member_path(relative):
    path = PurePosixPath(relative)
    if not path.parts or path.is_absolute() or path.as_posix() != relative or '..' in path.parts:
        raise ValueError('expected a packet-relative file path')
    return path


def read_file(packet, relative=None, *, revision=SNAPSHOT):
    """Read a report or packet member as its original blob bytes."""
    item = entry(packet, revision)
    if relative is None and item.kind == 'blob':
        reference = item.oid
    elif relative is not None and item.kind == 'tree':
        reference = item.oid + ':' + member_path(relative).as_posix()
    else:
        raise ValueError('a packet requires a file path and a standalone report takes none')
    return git_bytes('cat-file', 'blob', reference)


def export_tree(reference, output):
    """Extract a pinned tree into an existing disposable output directory."""
    if not OBJECT_ID.fullmatch(reference):
        raise ValueError('expected a pinned tree or commit ID')
    with subprocess.Popen(git_command('archive', '--format=tar', reference),
                          env=git_environment(), stdout=subprocess.PIPE) as archive:
        try:
            with tarfile.open(fileobj=archive.stdout, mode='r|') as stream:
                stream.extractall(output, filter='data')
        finally:
            archive.stdout.close()
        if archive.wait() != 0:
            raise RuntimeError('could not extract pinned archive')


def export(packet, output, relative=None):
    """Create a fresh export directory with the original report or packet bytes."""
    item = entry(packet)
    if item.kind == 'tree' and relative is None:
        output.mkdir(parents=True, exist_ok=False)
        export_tree(item.oid, output)
        return
    data = read_file(packet, relative)
    name = member_path(relative).name if relative is not None else packet
    output.mkdir(parents=True, exist_ok=False)
    (output / name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', help='catalogue name from handoff/ARCHIVE.md')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--file', help='one file relative to the root of the selected packet')
    args = parser.parse_args()
    try:
        export(args.packet, args.output, args.file)
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f'Archived evidence unavailable: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
