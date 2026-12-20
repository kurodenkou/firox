import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


BIN = Path(__file__).resolve().parents[1] / "system_files/usr/bin"


class FileMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_quarantine_restore_preserves_collisions(self):
        scan = runpy.run_path(str(BIN / "firox-virusscan"))
        original = self.root / "example.txt"
        original.write_text("quarantined")
        with patch.dict(scan["restore"].__globals__, QUARANTINE=str(self.root / "quarantine")):
            qid = scan["quarantine"](str(original), "test")
            original.write_text("new original")
            first = self.root / "example (restored).txt"
            first.write_text("previous restore")
            restored = Path(scan["restore"](qid))
        self.assertEqual(restored.name, "example (restored 2).txt")
        self.assertEqual(restored.read_text(), "quarantined")
        self.assertEqual(first.read_text(), "previous restore")
        self.assertEqual(original.read_text(), "new original")

    def test_large_rsync_diagnostics_and_progress(self):
        backup = runpy.run_path(str(BIN / "firox-backup"))
        fake = self.root / "rsync"
        fake.write_text("#!/usr/bin/python3\nimport signal, sys\nsignal.alarm(3)\n"
                        "sys.stderr.write('x' * 1048576)\nprint('45%')\nsys.exit(23)\n")
        fake.chmod(0o700)
        updates = []
        with patch.dict(os.environ, PATH=str(self.root)):
            rc, errors = backup["rsync"]([], updates.append)
        self.assertEqual((rc, len(errors), updates), (23, 1048576, [45]))

    def test_partial_backup_preserves_last_success_and_diagnostics(self):
        backup = runpy.run_path(str(BIN / "firox-backup"))
        state = {"last_success": 123}
        diagnostics = "unreadable report.txt\npartial transfer"
        with patch.dict(backup["_run_backup"].__globals__, STATE_DIR=str(self.root),
                        load_conf=lambda: {"DEST": str(self.root)}, dest_available=lambda _: True,
                        excludes=lambda _: [], can_hardlink=lambda _: False, save_state=state.update,
                        rsync=lambda *_: (23, diagnostics)):
            self.assertNotEqual(backup["_run_backup"](True), 0)
        self.assertEqual(state["last_success"], 123)
        self.assertFalse(state["running"])
        self.assertIn("Partial backup", state["message"])
        self.assertEqual((self.root / "backup.partial.log").read_text(), diagnostics)

    def test_partial_proton_cleanup_reports_remaining_version_and_bytes(self):
        clean = runpy.run_path(str(BIN / "firox-cleanmgr"))
        size = Mock(side_effect=[100, 60, 200, 0])
        with patch.dict(clean["clean_old_protons"].__globals__,
                        old_protons=lambda: ["GE-Proton1", "GE-Proton2"], du=size), \
                patch("shutil.rmtree", side_effect=[PermissionError("busy"), None]):
            with self.assertRaisesRegex(OSError, "240 bytes.*GE-Proton1"):
                clean["clean_old_protons"]()
