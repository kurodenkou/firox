import os
from pathlib import Path
import runpy
import shutil
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch


BIN = Path(__file__).resolve().parents[1] / "system_files/usr/bin"


class FileMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_compare_restore_text_and_missing_current_file(self):
        compare = runpy.run_path(str(BIN / "firox-backup"))["compare_backup"]
        saved, current = self.root / "saved", self.root / "current"
        saved.write_text("original\n")
        sides, _ = compare(saved, current)
        self.assertIn("missing", sides[1])
        current.write_text("edited\n")
        _, diff = compare(saved, current)
        self.assertIn("-original", diff)
        self.assertIn("+edited", diff)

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
                        load_conf=lambda: {"DEST": str(self.root)}, destination_problem=lambda *_, **kw: "",
                        excludes=lambda _: [], can_hardlink=lambda _: False, save_state=state.update,
                        rsync=lambda *_: (23, diagnostics)):
            self.assertNotEqual(backup["_run_backup"](True), 0)
        self.assertEqual(state["last_success"], 123)
        self.assertFalse(state["running"])
        self.assertEqual(state["outcome"], "Partial")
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

    def test_destination_problems(self):
        problem = runpy.run_path(str(BIN / "firox-backup"))["destination_problem"]
        self.assertIn("Disconnected", problem({"DEST": str(self.root / "absent")}))
        conf = {"DEST": str(self.root)}
        self.assertEqual(problem(conf), "")
        with patch("os.statvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)):
            self.assertIn("Read-only", problem(conf))
        with patch("os.statvfs", return_value=SimpleNamespace(f_flag=0, f_blocks=100, f_bavail=0)):
            self.assertIn("No free space", problem(conf))

    @unittest.skipUnless(shutil.which("rsync"), "requires rsync")
    def test_restore_previews_preserve_destination(self):
        backup = runpy.run_path(str(BIN / "firox-backup"))
        snapshot = self.root / "backup"
        home = self.root / "home"
        snapshot.mkdir()
        home.mkdir()
        (snapshot / "saved").write_text("backup")
        (snapshot / "fresh").write_text("new")
        (home / "saved").write_text("old")
        with patch.dict(backup["restore_preview"].__globals__, HOME=str(home)):
            lines = backup["restore_preview"](["rsync", "-a", str(snapshot) + "/", str(home) + "/"])
            self.assertIn(f"Replace   {home}/saved", lines)
            self.assertIn(f"Create   {home}/fresh", lines)
            self.assertFalse((home / "fresh").exists())
            self.assertEqual((home / "saved").read_text(), "old")
            target = backup["restore_target"](str(snapshot / "saved"), str(snapshot),
                                              {str(home / "saved (restored)")})
            self.assertEqual(target, str(home / "saved (restored 2)"))

    def test_cleanup_retry_includes_only_incomplete_categories(self):
        clean = runpy.run_path(str(BIN / "firox-cleanmgr"))
        items = [clean["Item"](name, name, "", "", measure=Mock(side_effect=[100, left]),
                               clean=Mock()) for name, left in [("complete", 0), ("partial", 30)]]
        results = clean["cleanup_results"](items, Mock())
        self.assertEqual([item.key for item, _, retry in results if retry], ["partial"])
        self.assertIn("70 bytes removed", results[1][1])
        self.assertIn("30 bytes remaining", results[1][1])

    def test_probe_preserves_existing_files(self):
        backup = runpy.run_path(str(BIN / "firox-backup"))
        for name in (".linktest-a", ".linktest-b"):
            (self.root / name).write_text(name)
        self.assertTrue(backup["can_hardlink"](self.root))
        self.assertEqual(sorted(p.read_text() for p in self.root.iterdir()), [".linktest-a", ".linktest-b"])

    def test_missing_or_replaced_volume(self):
        problem = runpy.run_path(str(BIN / "firox-backup"))["destination_problem"]
        conf = dict(DEST=str(self.root), DEST_MOUNT="/usb", DEST_VOLUME="disk-a")
        for identity in [("/", "system"), ("/usb", "disk-b"), ("/usb", "disk-a")]:
            with patch.dict(problem.__globals__, mount_identity=lambda _: identity):
                self.assertEqual(bool(problem(conf)), identity != ("/usb", "disk-a"))

    @unittest.skipUnless(shutil.which("rsync"), "requires rsync")
    def test_staged_restore_and_cancellation(self):
        import threading
        restore = runpy.run_path(str(BIN / "firox-backup"))["restore_item"]
        src, dst = self.root / "source", self.root / "restored"
        src.mkdir()
        (src / "original").write_text("saved")
        cancelled = threading.Event()
        self.assertTrue(restore(src, dst, cancelled))
        (dst / "original").write_text("keep")
        with self.assertRaises(FileExistsError):
            restore(src, dst, cancelled)
        cancelled.set()
        self.assertFalse(restore(src, self.root / "another", cancelled))
        self.assertEqual((dst / "original").read_text(), "keep")
        self.assertEqual(set(self.root.iterdir()), {src, dst})

    def test_successful_vacuum_with_large_recent_journal(self):
        clean = runpy.run_path(str(BIN / "firox-cleanmgr"))
        journal = clean["Item"]("journal", "Logs", "", "", system=True, measure=lambda: 2**28)
        result = Mock(stdout="done journal\n", returncode=0)
        with patch.dict(clean["cleanup_results"].__globals__, run=Mock(return_value=result)):
            self.assertEqual(clean["cleanup_results"]([journal], Mock()), [(journal, "Vacuum completed", False)])
