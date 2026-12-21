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

    def test_trial_drive_links_keep_or_discard_and_cleanup(self):
        profiles = self.runner["profiles"]
        source = self.root / "source"
        source.mkdir()
        (source / "original").write_text("before")
        (source / "absolute").symlink_to(source / "original")
        (source / "relative").symlink_to("../source/original")
        (source / "pfx").symlink_to(".")
        program = str(source / "app.exe")
        builds = Path(self.runner["PROTONS"])
        build = builds / "GE-Proton1"
        build.mkdir(parents=True)
        (build / "proton").touch()
        (builds / "GE-Proton2").mkdir()
        cleanup = runpy.run_path(str(USR / "bin/firox-cleanmgr"))
        options = {"build": str(build), "display": "XWayland", "renderer": "WineD3D"}
        trial = profiles.copy_drive(source, options)
        self.assertNotIn(str(build), cleanup["old_protons"]())
        (trial / "relative").write_text("after")
        self.assertEqual((trial / "absolute").read_text(), "after")
        self.assertEqual((source / "original").read_text(), "before")
        self.assertEqual((trial / "pfx").resolve(), trial)
        self.assertEqual(profiles.current(program, source), str(source))
        profiles.save(program, source, source, trial)
        self.assertFalse((trial.parent / "pending.json").exists())
        self.assertNotIn(str(build), cleanup["old_protons"]())
        self.assertEqual(profiles.mapped(program, source, trial), str(trial / "app.exe"))
        env = profiles.apply_env({}, trial)
        self.assertEqual((env["PROTONPATH"], env["PROTON_ENABLE_WAYLAND"], env["PROTON_USE_WINED3D"]),
                         (str(build), "0", "1"))
        automatic = profiles.copy_drive(trial, {})
        with self.assertRaises(ValueError):
            profiles.save(program, source, source, automatic)
        profiles.save(program, source, trial, automatic)
        self.assertIn(str(build), cleanup["old_protons"]())
        self.assertEqual(profiles.apply_env({}, automatic), {"WINEPREFIX": str(automatic)})

    def test_report_only_uses_observed_build_and_handles_absent_probes(self):
        log = self.root / "host.log"
        log.write_text("Starting umu")
        self.assertEqual(self.runner["observed_proton"](log, "GE-Proton"), "")
        log.write_text("INFO: Running 'GE-Proton7' using runtime 'steamrt4'")
        self.assertEqual(Path(self.runner["observed_proton"](log, "GE-Proton")).name, "GE-Proton7")
        with patch("shutil.which", return_value=None):
            result = self.runner["profiles"].vulkan_report(self.root)
        self.assertIn("32-bit Vulkan: unverified", result)
        self.assertIn("64-bit Vulkan: unverified", result)
