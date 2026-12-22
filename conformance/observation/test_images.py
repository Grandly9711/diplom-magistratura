"""Test image preparation before any owned PostgreSQL/container side effect.

Docker is replaced by a local command fixture or mock. These checks establish
runner ordering and immutable-ID use; they do not count as live Docker evidence.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("observation_check", HERE / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class ImagePreparation(unittest.TestCase):
    """Check how the stand resolves required process images before container creation.

    A missing image stops setup, and an already resolved image is identified by its
    immutable Docker ID.
    """
    def test_missing_process_image_prevents_stand_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake = root / "docker"
            fake.write_text("#!" + sys.executable + "\n" + """
import json, os, sys
with open(os.environ['APRIME_TEST_DOCKER_LOG'], 'a') as log:
    log.write(json.dumps(sys.argv[1:]) + '\\n')
if sys.argv[1:3] == ['image', 'inspect'] and sys.argv[-1] == 'postgres:latest':
    print(json.dumps([{'Id':'sha256:'+'a'*64, 'RepoDigests':['postgres@sha256:'+'c'*64]}]))
    sys.exit(0)
sys.exit(1)
""")
            fake.chmod(0o700)
            log = root / "commands.jsonl"
            environment = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                               APRIME_TEST_DOCKER_LOG=str(log))
            output = root / "output"
            result = subprocess.run([sys.executable, "-I", "-B", str(HERE / "check.py"),
                                     "--postgres", "--postgres-image", "postgres:latest",
                                     "--process-image", "golang:latest", "--output", str(output)],
                                    env=environment, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("local Docker image unavailable: golang:latest", result.stdout,
                          "image refusal must precede stand creation")
            report = json.loads((output / "report.json").read_text())
            self.assertFalse(report["preparation"]["accepted"])
            commands = [json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual(len(commands), 2)
            self.assertTrue(all(command[:2] == ["image", "inspect"] for command in commands),
                            "missing process image created a container or pulled an image")

    def test_mutable_tags_are_resolved_once_and_started_by_id(self):
        expected = {"postgres:latest": "sha256:" + "a" * 64,
                    "golang:latest": "sha256:" + "b" * 64}

        def inspect(command, **kwargs):
            self.assertEqual(command[:3], ["docker", "image", "inspect"])
            return SimpleNamespace(returncode=0, stdout=json.dumps([
                {"Id": expected[command[-1]], "RepoDigests": []}]))

        with patch.object(check.subprocess, "run", side_effect=inspect) as docker:
            images = check.local_images("postgres:latest", "golang:latest")
        self.assertEqual(docker.call_count, 2)
        self.assertEqual(images["process"]["Id"], expected["golang:latest"])

        class Stand(check.LocalStand):
            """Capture the Docker operations that the fixture would issue for the
            selected PostgreSQL image.

            The test checks the recorded image ID without starting a database.
            """
            name = "owned-fixture"
            image = images["postgres"]
            commands = []

            def run(self, command):
                self.commands.append(command)
                return "owned-container"

            def script(self, database, statement):
                return "PostgreSQL 18.6 fixture"

        stand = Stand()
        with patch.object(check.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout="PostgreSQL init process complete", stderr="")):
            stand.up()
        self.assertEqual(len(stand.commands), 1, "tag was resolved again after preparation")
        command = stand.commands[0]
        self.assertEqual(command[-1], expected["postgres:latest"], "mutable tag reached Docker run")
        self.assertIn("--pull=never", command)


if __name__ == "__main__":
    unittest.main()
