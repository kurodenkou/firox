import fcntl
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

USR = Path(__file__).resolve().parents[1] / "system_files/usr"
sys.path.insert(0, str(USR / "lib/firox/python"))
import firox_launcher


class WindowsPrograms(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.root / "data"),
                                     XDG_STATE_HOME=str(self.root / "state"),
                                     WINEPREFIX=str(self.root / "prefix")))
        self.runner = runpy.run_path(str(USR / "bin/firox-windows"))

    def test_shortcuts_and_prefix(self):
        prefix = os.environ["WINEPREFIX"]
        for root in ("ProgramData", "users/steamuser/AppData/Roaming"):
            directory = Path(prefix, "drive_c", root, "Microsoft/Windows/Start Menu/Programs/Office")
            directory.mkdir(parents=True)
            (directory / "Writer.LNK").touch()
        [(label, link)] = self.runner["installed_apps"](prefix)
        self.assertEqual(label, "Office/Writer")
        self.assertEqual(self.runner["command"](link, []), ["start.exe", "/unix", link])
        [launcher] = firox_launcher.write_launcher(str(self.root / "launchers"), "Writer", link, prefix=prefix)
        self.assertIn(f"Exec=firox-windows --prefix {prefix}", Path(launcher).read_text())
        state = self.runner["host_state"]()
        with patch.dict(os.environ, WINEPREFIX=self.runner["PREFIX"]):
            self.assertNotEqual(state, self.runner["host_state"]())

    def test_unique_logs_and_retention(self):
        new = self.runner["launch_log"]
        with new("setup.exe") as active:
            fcntl.flock(active, fcntl.LOCK_EX)
            paths = set()
            for _ in range(33):
                with new("setup.exe") as log:
                    paths.add(Path(log.name))
            self.assertEqual(len(paths), 33)
            self.runner["prune_logs"]()
            self.assertTrue(Path(active.name).exists())
            self.assertEqual(sum(p.exists() for p in paths), 30)

    def test_desktop_launch_records_each_run(self):
        program = self.root / "sample.exe"
        program.touch(mode=0o700)
        fake = self.root / "umu"
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$WINEPREFIX" "$@"\n')
        fake.chmod(0o700)
        run = self.runner["run"]
        with patch.dict(run.__globals__, UMU=str(fake), first_run=lambda: False,
                        ensure_host=lambda *_: False, tty=lambda: False):
            for _ in range(2):
                self.assertEqual(run(str(program), ["argument with spaces"]), 0)
        logs = list(Path(self.runner["LOGS"]).glob("run-*.log"))
        self.assertEqual(len(logs), 2)
        self.assertTrue(all("argument with spaces" in p.read_text() for p in logs))
