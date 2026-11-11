#!/usr/bin/env python3
"""Export an original report or evidence packet using its neutral catalogue name."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = 'a09d5e1035783722737badddf0015030fe099c98'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', help='catalogue name from handoff/ARCHIVE.md')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        index = json.loads((ROOT / 'handoff/archive-index.json').read_text())
        if index['revision'] != SNAPSHOT:
            raise ValueError('archive revision mismatch')
        entry = index['entries'][args.packet]
        object_id = entry['object']
        if not re.fullmatch(r'[a-f0-9]{40}', object_id):
            raise ValueError('invalid Git object')
        command = ['git', '-C', str(ROOT)]
        args.output.mkdir(parents=True, exist_ok=False)
        if entry['type'] == 'tree':
            with subprocess.Popen([*command, 'archive', '--format=tar', object_id], stdout=subprocess.PIPE) as archive:
                with tarfile.open(fileobj=archive.stdout, mode='r|') as stream:
                    stream.extractall(args.output, filter='data')
                if archive.wait() != 0:
                    raise RuntimeError('could not extract pinned evidence')
        elif entry['type'] == 'blob' and Path(args.packet).name == args.packet:
            (args.output / args.packet).write_bytes(subprocess.check_output([*command, 'cat-file', 'blob', object_id]))
        else:
            raise ValueError('unsupported archived object')
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f'Archived evidence unavailable: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
