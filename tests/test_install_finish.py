from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


class FinishInstall(unittest.TestCase):
    def test_boot_partition_before_root(self):
        installer = Path(__file__).resolve().parents[1] / "netinstall/rootfs/usr/libexec/firox-netinstall/installer"
        finish = runpy.run_path(str(installer))["finish"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "mounted"
            log = root / "install.log"
            log.write_text("install output")
            mounts = []

            def run(cmd, **kwargs):
                mounts.append(tuple(cmd[:2]))
                if cmd[:2] == ["mount", "root"]:
                    (target / "ostree/deploy/firox/deploy/test.0").mkdir(parents=True)
                return Mock(returncode=0)

            parts = [{"fstype": "ext4", "path": "boot"}, {"fstype": "btrfs", "path": "root"}]
            with patch.dict(finish.__globals__, TARGET=str(target), LOG=str(log), label=Mock(),
                            partitions=lambda _: parts, run=run):
                finish({"path": "disk"})
            self.assertEqual(mounts, [("mount", "boot"), ("umount", "-R"),
                                      ("mount", "root"), ("umount", "-R")])
            var = target / "ostree/deploy/firox/var"
            self.assertTrue((var / "lib/firox/oobe").is_file())
            self.assertEqual((var / "log/firox-install.log").read_text(), log.read_text())
