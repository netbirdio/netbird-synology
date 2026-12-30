"""Run the CLI wrapper and removal hooks against a fake NetBird binary."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PackageCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="netbird-cli-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.var = self.base / "var"
        self.var.mkdir()
        self.bin = self.base / "target/bin"
        self.bin.mkdir(parents=True)
        self.calls = self.base / "calls"

    def script(self, path, body):
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def test_root_cli_does_not_use_package_state_as_home(self):
        self.script(self.bin / "netbird.bin", 'printf "%s %s\\n" "$HOME" "$*"\n')
        self.script(self.base / "id", 'echo "$TEST_UID"\n')
        source = (ROOT / "spk/wrapper/netbird").read_text()
        for old, new in (("/var/packages/netbird/var", self.var), ("/var/packages/netbird/target", self.base / "target")):
            source = source.replace('="' + old + '"', '="' + str(new) + '"')
        for uid, home in (("0", "/root"), ("1026", str(self.var))):
            with self.subTest(uid=uid):
                result = subprocess.run(["sh", "-c", source, "netbird", "status", "--detail"], capture_output=True, text=True,
                                        env={"PATH": f"{self.base}:{os.defpath}", "HOME": "/unused", "TEST_UID": uid}, timeout=5)
                self.assertEqual(result.stdout, f"{home} status --detail\n", result.stderr)

    def test_removal_hooks_only_contact_a_tracked_daemon(self):
        self.script(self.bin / "netbird", 'echo "$*" >> "$TEST_CALLS"\n')
        env = {"PATH": os.defpath, "SYNOPKG_PKGVAR": str(self.var), "TEST_CALLS": str(self.calls),
               "SYNOPKG_PKGDEST": str(self.base / "target")}
        pid = self.var / "netbird.pid"
        for hook in ("preuninst", "preupgrade"):
            for content in (None, "", "999999999\n"):
                with self.subTest(hook=hook, content=content):
                    pid.unlink() if pid.exists() else None
                    if content is not None:
                        pid.write_text(content)
                    subprocess.run(["sh", str(ROOT / "spk/scripts" / hook)], env=env, check=True, timeout=5)
                    self.assertFalse(self.calls.exists())
            if Path("/proc/self").exists():
                pid.write_text(str(os.getpid()))
                subprocess.run(["sh", str(ROOT / "spk/scripts" / hook)], env=env, check=True, timeout=5)
                self.assertIn(" down ", self.calls.read_text())
                self.calls.unlink()


if __name__ == "__main__":
    unittest.main()
