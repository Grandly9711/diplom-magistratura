#!/usr/bin/env python3
"""Exercise private CI-file creation; real authority is tested by ciscope.

Only synthetic tokens/CA keys in a disposable directory are used. Refusal must
leave no new credential directory and must preserve pre-existing operator data.
"""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    """Check the observer's rendered Kubernetes configuration and credential inputs.

    Cases cover token lifetime, private-key exposure and selection of the expected
    authentication mechanism for the scoped observer.
    """
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='ci-config-')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.ca = self.root/'ca.crt'
        self.key = self.root/'synthetic.key'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-keyout', str(self.key), '-out', str(self.ca), '-subj', '/CN=synthetic-CI-CA'],
                       check=True, capture_output=True, timeout=15)
        self.output = self.root/'output'

    def probe(self, seconds=300, kind='TokenRequest', token='synthetic-token-never-print', success=False):
        request = {'apiVersion':'authentication.k8s.io/v1', 'kind':kind, 'status':{
            'expirationTimestamp':(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=seconds)).isoformat(), 'token':token}}
        run = subprocess.run([sys.executable, '-I', '-B', str(ROOT/'scripts/ci-observer-config.py'),
                              '--server', 'https://127.0.0.1:6443', '--ca-file', str(self.ca),
                              '--namespace', 'ci-demo', '--output', str(self.output)], input=json.dumps(request),
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0 if success else 1, run.stdout+run.stderr)
        self.assertNotIn('synthetic-token', run.stdout+run.stderr)
        return run

    def test_private_tokenfile_config_has_no_admin_key(self):
        self.probe(success=True)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        for p in self.output.iterdir():
            self.assertEqual(p.stat().st_mode & 0o777, 0o600);self.assertEqual(p.stat().st_uid, os.getuid())
        config = json.loads((self.output/'client.json').read_text())
        self.assertEqual(config['users'], [{'name':'ci-observer', 'user':{'tokenFile':'token'}}])
        self.assertEqual((self.output/'token').read_text(), 'synthetic-token-never-print')

    def test_expired_and_excessive_token_lifetime_refuse(self):
        for seconds in (-1, 20, 601, 3600):
            with self.subTest(seconds=seconds):
                self.probe(seconds=seconds);self.assertFalse(self.output.exists())

    def test_private_key_cannot_be_copied_as_public_ca(self):
        self.ca.write_text(self.ca.read_text()+self.key.read_text())
        self.probe();self.assertFalse(self.output.exists())

    def test_existing_output_is_not_overwritten_or_deleted(self):
        self.output.mkdir();(self.output/'operator-data').write_text('keep')
        self.probe();self.assertEqual((self.output/'operator-data').read_text(), 'keep')

    def test_wrong_receipt_and_whitespace_token_refuse(self):
        self.probe(kind='Config');self.assertFalse(self.output.exists())
        self.probe(token='token\ninjected');self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
