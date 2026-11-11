#!/usr/bin/env python3
"""Disposable-root fixtures for persistent k3s admin safety, never a live host.

Run only in the documented Docker container with private tmpfs /stand and
/etc/rancher/k3s. Real metadata, /proc argv and another UID's access are checked.
systemctl/install/network operations are explicit fixtures, not live k3s proof.
"""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SETUP_SOURCE = ROOT/'scripts/k3s-test-server-setup.sh'
if '--setup-source' in sys.argv:
    index = sys.argv.index('--setup-source')
    SETUP_SOURCE = Path(sys.argv[index+1]).resolve()
    del sys.argv[index:index+2]
spec = importlib.util.spec_from_file_location('k3s_admin', ROOT/'scripts/check-k3s-admin.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class AdminProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='admin-', dir='/stand')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.root.chmod(0o755)
        self.admin = guard.ADMIN
        self.admin.write_text('synthetic-admin-secret-never-print\n')
        self.admin.chmod(0o600)
        self.addCleanup(lambda: self.admin.unlink(missing_ok=True))
        self.binary = self.root/'k3s'
        self.binary.write_text('synthetic root-owned executable fixture\n')
        self.binary.chmod(0o755)
        self.args = [str(self.binary), 'server', '--write-kubeconfig', str(self.admin),
                     '--write-kubeconfig-mode', '0600', '--write-kubeconfig-group', 'root']
        self.fragment = self.root/'k3s.service'
        self.write_unit(self.args)
        (self.root/'server').write_text('import time\ntime.sleep(60)\n')
        self.children = []
        self.addCleanup(self.stop_children)
        self.child = self.start_server()
        self.systemctl = self.root/'systemctl'
        self.systemctl.write_text('#!/bin/sh\ncase "$5" in\nFragmentPath) printf "%s" "$FIXTURE_UNIT";;\nMainPID) printf "%s" "$FIXTURE_PID";;\nDropInPaths) printf "%s" "${FIXTURE_DROPINS:-}";;\nNeedDaemonReload) printf "%s" "${FIXTURE_RELOAD:-no}";;\n*) exit 1;;\nesac\n')
        self.systemctl.chmod(0o755)
        self.busctl = self.root/'busctl'
        self.busctl.write_text('#!/bin/sh\nprintf "%s" "$FIXTURE_START"\n')
        self.busctl.chmod(0o755)

    def write_unit(self, args, extra=''):
        self.fragment.write_text('[Service]\nUser=root\nEnvironment=K3S_TOKEN=synthetic-secret\nExecStartPre=-/sbin/modprobe overlay\nExecStart='+shlex.join(args)+'\n'+extra)

    def start_server(self):
        child = subprocess.Popen(self.args, executable=sys.executable, cwd=self.root,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.children.append(child)
        return child

    def stop_children(self):
        for child in self.children:
            if child.poll() is None:
                child.terminate()
            child.communicate(timeout=5)

    def probe(self, expected, **extra):
        start = {'type':'a(sasbttttuii)', 'data':[[str(self.binary), self.args, False, 1, 1, 0, 0, self.child.pid, 0, 0]]}
        environment = dict(os.environ, PATH=str(self.root)+':'+os.environ['PATH'],
                           FIXTURE_UNIT=str(self.fragment), FIXTURE_PID=str(self.child.pid), FIXTURE_START=json.dumps(start))
        environment.update(extra)
        run = subprocess.run([sys.executable, '-I', '-B', str(ROOT/'scripts/check-k3s-admin.py')],
                             env=environment, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, expected, run.stdout+run.stderr)
        self.assertNotIn('synthetic-secret', run.stdout+run.stderr)
        self.assertNotIn('synthetic-admin-secret', run.stdout+run.stderr)
        self.assertIn('PASS:' if expected == 0 else 'FAIL:', run.stdout+run.stderr)
        if expected:
            self.assertNotIn('PASS:', run.stdout)

    def test_private_profile_and_restart_remain_usable(self):
        self.probe(0)
        self.child.terminate();self.child.wait(timeout=5)
        self.child = self.start_server()
        self.probe(0)
        self.assertEqual(self.admin.stat().st_mode & 0o777, 0o600)

    def test_k3s_redacted_process_title_is_supported(self):
        self.child.terminate();self.child.wait(timeout=5)
        self.child = subprocess.Popen(['k3s server', 'server'], executable=sys.executable, cwd=self.root,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.children.append(self.child)
        self.probe(0)

    def test_stale_or_malformed_effective_exec_record_refuses(self):
        self.probe(1, FIXTURE_START='{}')
        value = {'type':'a(sasbttttuii)', 'data':[[str(self.binary), self.args, False, 1, 1, 0, 0, self.child.pid+10000, 0, 0]]}
        self.probe(1, FIXTURE_START=json.dumps(value))

    def test_mode_and_owner_are_checked_without_repair(self):
        self.admin.chmod(0o644);self.probe(1)
        self.assertEqual(self.admin.stat().st_mode & 0o777, 0o644)
        self.admin.chmod(0o600);os.chown(self.admin, 65534, 65534);self.probe(1)
        os.chown(self.admin, 0, 0)

    def test_another_uid_cannot_read_with_traversable_parents(self):
        args = ['setpriv', '--reuid=65534', '--regid=65534', '--clear-groups', 'cat', str(self.admin)]
        denied = subprocess.run(args, capture_output=True)
        self.assertEqual(denied.returncode, 1);self.assertFalse(denied.stdout)
        self.assertEqual(self.admin.read_text(), 'synthetic-admin-secret-never-print\n')
        self.admin.chmod(0o644)
        allowed = subprocess.run(args, capture_output=True)
        self.assertEqual(allowed.returncode, 0);self.assertEqual(allowed.stdout, self.admin.read_bytes())

    def test_safe_file_cannot_hide_unsafe_persistent_mode(self):
        args = self.args.copy();args[5] = '0644';self.write_unit(args);self.probe(1)
        self.args = args
        self.probe(1)  # Even the loaded command agrees: a manual chmod is insufficient.

    def test_live_argv_must_match_persistent_profile(self):
        self.write_unit(self.args+['--node-name', 'different']);self.probe(1)

    def test_dropins_and_stale_manager_configuration_refuse(self):
        self.probe(1, FIXTURE_DROPINS='/etc/systemd/system/k3s.service.d/override.conf')
        self.probe(1, FIXTURE_RELOAD='yes')

    def test_unit_expansion_duplicate_flags_and_hooks_refuse(self):
        for args, extra in [(self.args+['--write-kubeconfig-mode=0644'], ''),
                            (self.args+['-o/other'], ''), (self.args+['$EXTRA_ARGS'], ''),
                            (self.args+['--'], ''), (self.args, 'ExecStartPost=/bin/chmod 644 '+str(self.admin)+'\n')]:
            with self.subTest(args=args, extra=extra):
                self.write_unit(args, extra);self.probe(1)

    def test_symlinks_hardlinks_and_writable_unit_refuse(self):
        link = self.admin.parent/'admin-link';self.addCleanup(lambda: link.unlink(missing_ok=True))
        os.link(self.admin, link);self.probe(1);link.unlink()
        self.fragment.chmod(0o666);self.probe(1);self.fragment.chmod(0o644)
        backup = self.admin.parent/'saved-admin';self.admin.rename(backup);self.admin.symlink_to(backup);self.probe(1)
        self.admin.unlink();backup.rename(self.admin)

    def shell_install(self, branch, guard_exit=0):
        source = SETUP_SOURCE.read_text()
        self.assertTrue(source.rstrip().endswith('main "$@"'))
        library = self.root/'setup-library.sh';library.write_text(source[:source.rfind('main "$@"')])
        shell = '''
source "$FIXTURE_LIBRARY"
SKIP_K3S=false
if [[ "$FIXTURE_BRANCH" == skip ]]; then SKIP_K3S=true; fi
have() { [[ "$1" == k3s && "$FIXTURE_BRANCH" != fresh ]]; }
curl() { printf 'printf "%%s" "$INSTALL_K3S_EXEC" > "$FIXTURE_CAPTURE"\n'; }
verify_k3s_admin_config() { echo checked >> "$FIXTURE_GUARDS"; return "$FIXTURE_GUARD_EXIT"; }
kubectl() { echo called >> "$FIXTURE_KUBECTL"; echo Ready; }
install_k3s
'''
        environment = dict(os.environ, FIXTURE_LIBRARY=str(library), FIXTURE_BRANCH=branch,
                           FIXTURE_GUARD_EXIT=str(guard_exit), FIXTURE_CAPTURE=str(self.root/'install-args'),
                           FIXTURE_GUARDS=str(self.root/'guard-calls'), FIXTURE_KUBECTL=str(self.root/'kubectl-calls'))
        return subprocess.run(['bash', '-c', shell], env=environment, capture_output=True, text=True, timeout=15)

    def test_fresh_installer_persists_private_flags_before_api_use(self):
        run = self.shell_install('fresh');self.assertEqual(run.returncode, 0, run.stderr)
        args = shlex.split((self.root/'install-args').read_text())
        self.assertEqual(args, self.args[1:])
        self.assertTrue((self.root/'guard-calls').is_file(), 'fresh path bypassed admin guard')

    def test_rerun_and_skip_still_require_guard(self):
        for branch in ('existing', 'skip'):
            with self.subTest(branch=branch):
                path = self.root/'guard-calls';path.unlink(missing_ok=True)
                run = self.shell_install(branch);self.assertEqual(run.returncode, 0, run.stderr)
                self.assertTrue(path.is_file(), branch+' path bypassed admin guard')

    def test_unsafe_install_stops_before_any_api_use(self):
        for branch in ('fresh', 'existing', 'skip'):
            with self.subTest(branch=branch):
                calls = self.root/'kubectl-calls';calls.unlink(missing_ok=True)
                run = self.shell_install(branch, guard_exit=1)
                self.assertEqual(run.returncode, 1, 'unsafe admin guard was not propagated')
                self.assertFalse(calls.exists(), 'API used after failed admin guard')


if __name__ == '__main__':
    if os.geteuid() != 0 or os.environ.get('APRIME_DISPOSABLE_ROOT') != '/stand' or not Path('/.dockerenv').is_file():
        raise SystemExit('run only in the documented disposable Docker fixture; never on a host')
    unittest.main()
