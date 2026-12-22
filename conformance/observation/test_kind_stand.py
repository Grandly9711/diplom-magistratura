"""Verify owned-network configuration without changing any Docker network.

The live stand may need an explicit subnet when VPN routes exhaust Docker's
automatic pools. These fixtures check its exact command and early input refusal.
"""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("owned_kind", Path(__file__).with_name("kind_stand.py"))
kind = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kind)


class StandNetwork(unittest.TestCase):
    """Check which network a local kind run may create and under which profile a known
    endpoint-export failure is accepted.

    An invalid subnet must be rejected before any command is issued.
    """
    def test_only_explicit_profile_accepts_known_export_failure(self):
        known='failed to get api server port: 6443/tcp template parsing error: nil'
        with tempfile.TemporaryDirectory() as directory:
            stand=kind.Stand(Path(directory)/'stand','kind','kubectl','172.30.221.0/24',True)
            for internal,reason,allow,accepted in [(True,known,True,True),(False,known,True,False),(True,known,False,False),(True,'kubeadm init failed',True,False)]:
                with self.subTest(internal=internal,reason=reason,allow=allow):
                    stand.internal_endpoint=internal
                    with patch.object(kind.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout='',stderr=reason)):
                        if accepted:
                            stand.call(['kind','create','cluster'],allow_export_failure=allow)
                            self.assertEqual(stand.report['external_export_failure']['exit_code'],1)
                            self.assertEqual(stand.commands[-1]['exit'],1)
                        else:
                            with self.assertRaises(RuntimeError):stand.call(['kind','create','cluster'],allow_export_failure=allow)

    def test_invalid_subnet_refused_before_commands(self):
        for subnet in [None, "", "0.0.0.0/0", "172.30.221.1/24", "172.30.0.0/16", "8.8.8.0/24", "::/24"]:
            with self.subTest(subnet=subnet), tempfile.TemporaryDirectory() as directory:
                stand = kind.Stand(Path(directory) / "stand", "/not-opened/kind", "/not-opened/kubectl", subnet)
                with patch.object(kind.subprocess, "run") as run:
                    with self.assertRaisesRegex(kind.MissingPreparation, "private IPv4 /24"):
                        stand.preflight()
                    run.assert_not_called()
                self.assertFalse(stand.path.exists())

    def test_subnet_applies_only_to_owned_internal_network(self):
        class StopAfterNetwork(Exception):
            """Stop the fixture at its observed network-creation boundary so this test
            can inspect the requested subnet without starting a Kubernetes cluster.
            """
            pass

        with tempfile.TemporaryDirectory() as directory:
            stand = kind.Stand(Path(directory) / "stand", "kind", "kubectl", "172.30.221.0/24")
            stand.report["node_id"] = "sha256:" + "a" * 64
            commands = []

            def call(command, **kwargs):
                commands.append(command)
                if command[:3] == ["docker", "network", "create"]:
                    return "owned-network"
                if command[:3] == ["docker", "network", "inspect"]:
                    self.assertEqual(command[3], stand.name + "-network")
                    return json.dumps([{"IPAM":{"Config":[{"Subnet":"172.30.221.0/24", "Gateway":"172.30.221.1"}]}}])
                raise StopAfterNetwork()

            with patch.object(stand, "preflight"), patch.object(stand, "call", side_effect=call):
                with self.assertRaises(StopAfterNetwork):
                    stand.up(None)
            self.assertEqual(commands[0], ["docker", "network", "create", "--driver", "bridge",
                                          "--internal", "--subnet", "172.30.221.0/24", "--gateway", "172.30.221.1", stand.name + "-network"],
                             "explicit subnet was lost or isolation broadened")
            self.assertTrue(stand.network_created)
            self.assertEqual(len(commands), 3)
            self.assertEqual(commands[2][:3], ["kind", "create", "cluster"])
            config = json.loads((stand.path / "kind.json").read_text())
            host_mount = next(mount for mount in config["nodes"][0]["extraMounts"] if mount["containerPath"] == "/etc/hosts")
            self.assertTrue(host_mount["readOnly"], "node hosts mapping became writable")
            self.assertIn("172.30.221.1 host.docker.internal", Path(host_mount["hostPath"]).read_text())


if __name__ == "__main__":
    unittest.main()
