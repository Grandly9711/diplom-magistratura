"""Check that an invalid local tool cache cannot replace a verified destination."""
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest


PREPARE = Path(__file__).with_name("prepare-tool.sh")


class ToolPinTest(unittest.TestCase):
    """Check that status-rehearsal inputs resolve to the pinned binary and archive
    contents.

    Modified tools, wrong archive members and unsupported cache inputs must stop
    preparation.
    """
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.dest = self.root / "installed"
        self.dest.write_bytes(b"prior installation")
        self.cache = self.root / "cache"
        self.cache.write_bytes(b"incorrect release bytes")
        curl = self.root / "curl"
        curl.write_text('#!/bin/sh\ntouch "$CURL_USED"\nexit 1\n')
        curl.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}", CURL_USED=str(self.root / "network"))

    def refused(self, name, cache, *extra):
        proc = subprocess.run(["sh", PREPARE, name, self.dest, cache, *extra], env=self.env, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.dest.read_bytes(), b"prior installation")
        self.assertFalse((self.root / "network").exists())

    def test_altered_tool_or_archive(self):
        for tool in ("etcd", "kubectl", "kube-apiserver", "argocd"):
            with self.subTest(tool=tool):
                self.refused(tool, self.cache)

    def test_wrong_binary_in_envtest_archive(self):
        archive = self.root / "envtest.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            data = self.cache.read_bytes()
            info = tarfile.TarInfo("controller-tools/envtest/kubectl")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        self.refused("kubectl", self.root / "missing", archive)

    def test_directory_as_cache(self):
        self.refused("argocd", self.root)


if __name__ == "__main__":
    unittest.main()
