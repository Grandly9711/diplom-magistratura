#!/usr/bin/env python3
"""Fail closed before a legacy operator setup uses the k3s admin kubeconfig.

The supported systemd profile has literal server argv with explicit private
kubeconfig output/mode/group. CLI flags override k3s config files. Existing or
--skip-k3s installs are inspected, never restarted, chmodded or rotated here.
Unknown launch profiles require operator remediation; no unit/credential content
is printed. Root/systemd/binary integrity remains an operator trust assumption.
"""
import os
import json
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys

ADMIN = Path('/etc/rancher/k3s/k3s.yaml')


class UnsafeInstall(ValueError):
    """An installation cannot prove the supported persistent private profile."""


def require(ok, message):
    if not ok:
        raise UnsafeInstall(message)


def trusted_path(path, *, private=False):
    """Inspect metadata only; admin bytes never enter diagnostics or receipts."""
    for parent in reversed(path.parents):
        metadata = parent.lstat()
        require(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == 0 and
                not stat.S_IMODE(metadata.st_mode) & 0o022, 'untrusted path ancestor')
    metadata = path.lstat()
    require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0 and
            not stat.S_IMODE(metadata.st_mode) & 0o022, 'untrusted installation file')
    if private:
        require(metadata.st_gid == 0 and stat.S_IMODE(metadata.st_mode) == 0o600 and
                metadata.st_nlink == 1, 'admin kubeconfig must be root:root 0600, without links')


def server_argv(text):
    """Accept one literal systemd ExecStart, rejecting expansion and extra hooks.

    This intentionally supports the installer's direct server profile, not shell
    wrappers or arbitrary systemd drop-ins. Root operator changes are explicit.
    """
    service, starts = False, []
    text = re.sub(r'\\\r?\n[ \t]*', ' ', text)
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(('#', ';')):
            continue
        if line.startswith('['):
            service = line == '[Service]'
            continue
        if not service:
            continue
        key, separator, value = line.partition('=')
        require(separator, 'unsupported service syntax')
        key, value = key.strip(), value.strip()
        if key == 'ExecStart':
            starts.append(value)
        elif key.startswith('Exec'):
            require(key == 'ExecStartPre' and value in (
                '-/sbin/modprobe br_netfilter', '-/sbin/modprobe overlay'),
                'unsupported service execution hook')
        elif key in ('User', 'Group'):
            require(value in ('root', '0'), 'k3s server must run as root')
        elif key in ('RootDirectory', 'RootImage', 'BindPaths', 'BindReadOnlyPaths'):
            raise UnsafeInstall('unsupported service filesystem override')
    require(len(starts) == 1 and starts[0] and not any(c in starts[0] for c in '$%\\;'),
            'require one literal k3s server ExecStart without expansion')
    args = shlex.split(starts[0])
    require(len(args) > 2 and args[0].startswith('/') and Path(args[0]).name == 'k3s' and
            args[1] == 'server', 'require direct k3s server command')
    prefix = ['--write-kubeconfig', str(ADMIN), '--write-kubeconfig-mode', '0600',
              '--write-kubeconfig-group', 'root']
    require(args[2:8] == prefix, 'persistent server argv must begin with pinned output, 0600 and root group')
    require(not any(a == '--' or a.startswith('-o') or a.startswith('--write-kubeconfig') for a in args[8:]),
            'duplicate/ambiguous kubeconfig flags after protected prefix')
    return args


def inspect(fragment, effective_args, admin=ADMIN):
    """Compare persistent/effective systemd argv and file; never repair a host."""
    trusted_path(fragment)
    expected = server_argv(fragment.read_text())
    trusted_path(Path(expected[0]))
    require(effective_args == expected, 'effective server launch differs from persistent profile')
    trusted_path(admin, private=True)


def property_value(name):
    run = subprocess.run(['systemctl', 'show', 'k3s.service', '--value', '--property', name],
                         capture_output=True, text=True, timeout=10, check=False)
    require(run.returncode == 0, 'cannot inspect k3s systemd service')
    return run.stdout.strip()


def effective_start(pid):
    """Read typed ExecStart plus its actual PID; k3s redacts /proc argv itself.

    systemd/root are trusted. No serialized unit/argv containing secrets is ever
    printed. Unknown D-Bus schema or a stale execution record refuses.
    """
    run = subprocess.run(['busctl', '--json=short', 'get-property', 'org.freedesktop.systemd1',
                          '/org/freedesktop/systemd1/unit/k3s_2eservice',
                          'org.freedesktop.systemd1.Service', 'ExecStart'],
                         capture_output=True, text=True, timeout=10, check=False)
    require(run.returncode == 0, 'cannot inspect effective systemd ExecStart')
    value = json.loads(run.stdout)
    require(value.get('type') == 'a(sasbttttuii)' and isinstance(value.get('data'), list) and
            len(value['data']) == 1, 'unsupported effective ExecStart schema')
    entry = value['data'][0]
    require(isinstance(entry, list) and len(entry) == 10 and isinstance(entry[1], list) and
            entry[1] and all(isinstance(arg, str) for arg in entry[1]) and entry[0] == entry[1][0] and
            entry[2] is False and type(entry[7]) is int and entry[7] == pid and
            type(entry[3]) is int and entry[3] > 0 and entry[5] == 0,
            'effective ExecStart is not this running server')
    return entry[1]


def main():
    try:
        require(os.geteuid() == 0, 'run the installation check as root')
        require(property_value('DropInPaths') == '', 'unsupported k3s systemd drop-ins')
        require(property_value('NeedDaemonReload') == 'no', 'systemd daemon-reload/restart required')
        fragment = property_value('FragmentPath')
        require(fragment and Path(fragment).is_absolute(), 'missing systemd service fragment')
        pid = property_value('MainPID')
        require(pid.isdecimal() and int(pid) > 0, 'k3s server is not running')
        process = Path('/proc') / pid
        require(process.stat().st_uid == 0, 'k3s process must be root owned')
        inspect(Path(fragment), effective_start(int(pid)))
    except (UnsafeInstall, OSError, ValueError, TypeError, subprocess.SubprocessError) as error:
        reason = str(error) if isinstance(error, UnsafeInstall) else 'cannot inspect required service metadata'
        print('FAIL: '+reason+'. Keep admin credentials out of CI. '
              'Operator: configure one direct systemd ExecStart with explicit '
              '--write-kubeconfig /etc/rancher/k3s/k3s.yaml --write-kubeconfig-mode 0600 '
              '--write-kubeconfig-group root, review other server options, then daemon-reload/restart '
              'and verify root:root 0600. See K3S_IOT_SETUP.md. No credentials were changed.', file=sys.stderr)
        return 1
    print('PASS: persistent/effective k3s admin profile and root:root 0600 metadata')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
