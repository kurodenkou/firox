import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / "system_files"
sys.path.insert(0, str(ROOT / "usr/lib/firox/python"))
import firox_workspace as desktop


class DesktopSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(desktop, CONFIG=self.tmp / "config", STATE=self.tmp / "session",
                                        LIVE=self.tmp / "live", RUNTIME=self.tmp / "runtime"))
        self.config = {"names": ["Work", "Personal"], "restore": True, "shortcuts": {"W-e": "C-F8"}}
        desktop.write(desktop.CONFIG, self.config)

    def test_shortcuts_and_workspaces_in_generated_config(self):
        root = ET.parse(ROOT / "etc/xdg/labwc/rc.xml").getroot()
        desktop.configure(root)
        self.assertEqual([n.text for n in root.findall("desktops/names/name")], ["Work", "Personal"])
        keys = {k.get("key"): k.find("action") for k in root.findall("keyboard/keybind")}
        self.assertEqual(keys["W-e"].get("name"), "None")
        self.assertEqual(keys["C-F8"].get("command"), "firox-open computer")
        self.assertEqual(keys["W-C-S-2"].get("to"), "2")
        self.assertNotIn("W-C-3", keys)

    def test_checkpoint_and_restore_only_existing_folders(self):
        window = {"id": "a" * 32, "app": "terminal", "paths": [str(self.tmp), "/missing-firox-folder"]}
        desktop.write(desktop.LIVE / "test.window", window)
        desktop.write(desktop.LIVE / "test.placement", {"workspace": "Personal", "output": "DP-1"})
        desktop.checkpoint()
        (desktop.LIVE / "test.window").unlink()
        desktop.begin()
        self.assertEqual(desktop.saved()[0]["workspace"], "Personal")
        root = ET.parse(ROOT / "etc/xdg/labwc/rc.xml").getroot()
        desktop.configure(root)
        rule = root.find(f"windowRules/windowRule[@identifier='{desktop.restore_id(window)}']")
        self.assertEqual(rule.find("action[@name='MoveToOutput']").get("output"), "DP-1")
        with patch("subprocess.Popen") as launch:
            desktop.restore()
            self.assertEqual(launch.call_args.args[0], ["firox-terminal", "--restore-folders", str(self.tmp)])
        desktop.write(desktop.CONFIG, {"restore": False})
        self.assertEqual(desktop.saved(), [])

    def test_workspace_shortcuts_modifier_order(self):
        self.assertEqual(desktop.key_id("C-W-S-1"), desktop.key_id("W-C-S-1"))
