"""Run with /usr/bin/python3 -B -m unittest discover -s tests on Firox."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, Gtk

USR = Path(__file__).resolve().parents[1] / "system_files/usr"
sys.path.insert(0, str(USR / "lib/firox/python"))
import firox_files as files

Explorer = runpy.run_path(str(USR / "bin/firox-explorer"), run_name="explorer")["Explorer"]


class FileSelections(unittest.TestCase):
    uris = ["file:///tmp/a%20b", "file:///tmp/%23%CE%BB"]

    def test_undo_requires_unchanged_tree_and_free_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            original, moved = Path(tmp) / "old", Path(tmp) / "new"
            moved.mkdir()
            child = moved / "document"
            child.write_text("before")
            stamp = files.move_stamp(moved)
            self.assertFalse(files.undo_conflict(original, moved, stamp))
            original.touch()
            self.assertIn("occupied", files.undo_conflict(original, moved, stamp))
            original.unlink()
            child.write_text("after")
            self.assertIn("changed", files.undo_conflict(original, moved, stamp))

    def test_eject_tracks_only_matching_live_transfers(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_RUNTIME_DIR=tmp,
                                                               XDG_STATE_HOME=tmp):
            mount = tmp + "/usb"
            steps = [("Copy", [], "/source", mount + "/file")]
            with files.register_activity(steps, "Copy") as record:
                self.assertEqual(files.drive_activities([mount]), ["Copy"])
                self.assertFalse(files.drive_activities([mount + "2"]))
            self.assertFalse(files.drive_activities([mount]))

    def test_formats(self):
        for cut in (True, False):
            offer = files.formats(self.uris, cut)
            self.assertEqual(offer[files.KDE_CUT], b"1" if cut else b"0")
            self.assertEqual(offer[files.TEXT].decode(), "/tmp/a b\n/tmp/#λ")
            self.assertEqual(files.parse_files(offer[files.GNOME], files.GNOME),
                             ("cut" if cut else "copy", self.uris))
            self.assertEqual(files.parse_files(b"# comment\r\n" + offer[files.URI_LIST], files.URI_LIST),
                             ("copy", self.uris))

    def test_invalid_offers(self):
        for data in (None, b"", b"not a URI", b"file:///tmp/good\nbad", b"\xff"):
            self.assertEqual(files.parse_files(data, files.URI_LIST), (None, []))

    def test_new_clipboard_survives_move(self):
        with patch.object(files, "clipboard_get", return_value=("copy", self.uris)), \
                patch.object(subprocess, "run") as run:
            self.assertFalse(files.clear_cut(self.uris))
            run.assert_not_called()

    def test_watcher(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "wl-paste"
            fake.write_text("""#!/bin/sh
case "$1" in
    --list-types) printf '%s\\n' "$TYPES" ;;
    *) case "$3" in
        x-special/gnome-copied-files) printf '%s\\nfile:///tmp/a' "$ACTION" ;;
        text/uri-list) printf 'file:///tmp/a\\r\\n' ;;
        application/x-kde-cutselection) printf 1 ;;
        *) exit 1 ;;
    esac ;;
esac
""")
            fake.chmod(0o700)
            snap = Path(d) / "firox-clipboard"
            for types, action in [([files.GNOME], "cut"), ([files.GNOME, files.URI_LIST], "copy"),
                                  ([files.URI_LIST, files.KDE_CUT], "cut"), ([files.URI_LIST], "copy")]:
                env = dict(os.environ, PATH=d + ":" + os.environ["PATH"], XDG_RUNTIME_DIR=d,
                           CLIPBOARD_STATE="data", ACTION=action, TYPES="\n".join(["text/plain", *types]))
                subprocess.run([USR / "bin/firox-clipboard", "_changed"], env=env, input=b"", check=True)
                mime = (snap / "type").read_text().strip()
                self.assertEqual(mime, files.GNOME if action == "cut" else files.URI_LIST)
                self.assertEqual(files.parse_files((snap / "data").read_bytes(), mime),
                                 (action, ["file:///tmp/a"]))


class Transfers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "dest"
        self.dest.mkdir()
        self.src = self.root / "a b"
        self.src.write_text("first")

    def test_collision_and_move(self):
        folder = self.root / "other"
        folder.mkdir()
        second = folder / self.src.name
        second.write_text("second")
        for move in (False, True):
            steps = files.transfer_steps([self.src.as_uri(), second.as_uri()], self.dest, move)
            self.assertEqual(len(steps), 2)
            for _, argv, _, _ in steps:
                subprocess.run(argv, check=True)
            self.assertEqual(self.src.exists(), not move)
        self.assertEqual(sorted(p.read_text() for p in self.dest.iterdir()),
                         ["first", "first", "second", "second"])

    def test_noop_and_recursive(self):
        self.assertEqual(files.transfer_steps([self.src.as_uri()], self.root, True), [])
        with self.assertRaises(ValueError):
            files.transfer_steps([self.root.as_uri()], self.dest, False)

    def test_drop_waits_for_result_and_never_requests_source_delete(self):
        view = Mock()
        view.get_path_at_pos.return_value = None
        window = Mock(icons=view)
        ctx, data = Mock(), Mock()
        data.get_target.return_value.name.return_value = files.URI_LIST
        data.get_data.return_value = self.src.as_uri().encode()
        with patch.object(Gtk, "drag_get_source_widget", return_value=Mock()), \
                patch.object(Gtk, "drag_finish") as finish:
            for action, success in [(Gdk.DragAction.COPY, True), (Gdk.DragAction.MOVE, False)]:
                ctx.get_selected_action.return_value = action
                Explorer.on_drop(window, view, ctx, 0, 0, data, 0, 42)
                finish.assert_not_called()
                uris, _, move, done = window.transfer.call_args.args
                self.assertEqual(uris, [self.src.as_uri()])
                self.assertEqual(move, action == Gdk.DragAction.MOVE)
                done(success)
                finish.assert_called_once_with(ctx, success, False, 42)
                finish.reset_mock()
            for action, raw in [(Gdk.DragAction.LINK, b"file:///tmp/a"), (Gdk.DragAction.COPY, b"")]:
                ctx.get_selected_action.return_value = action
                data.get_data.return_value = raw
                window.transfer.reset_mock()
                Explorer.on_drop(window, view, ctx, 0, 0, data, 0, 42)
                window.transfer.assert_not_called()
                finish.assert_called_once_with(ctx, False, False, 42)
                finish.reset_mock()

    def test_tab_copy_honors_action_and_waits(self):
        window, tab, ctx, data = Mock(), Mock(), Mock(), Mock()
        ctx.get_selected_action.return_value = Gdk.DragAction.COPY
        data.get_target.return_value.name.return_value = files.URI_LIST
        data.get_data.return_value = self.src.as_uri().encode()
        source = Mock()
        window.all_views.return_value = [source, tab.icons]
        with patch.object(Gtk, "drag_get_source_widget", return_value=source), \
                patch.object(Gtk, "drag_finish") as finish:
            Explorer.drop_on_tab(window, tab, ctx, data, 42)
            finish.assert_not_called()
            uris, target, move, done = window.transfer.call_args.args
            self.assertEqual((uris, target, move), ([self.src.as_uri()], tab.current, False))
            done(True)
            finish.assert_called_once_with(ctx, True, False, 42)

    def test_failed_cut_retains_clipboard(self):
        window = Mock()
        uris = [self.src.as_uri()]
        with patch.object(files, "clipboard_get", return_value=("cut", uris)), \
                patch.object(files, "clear_cut") as clear:
            Explorer.paste(window)
            clear.assert_not_called()
            window.transfer.call_args.kwargs["completed"](False)
            clear.assert_not_called()

    def test_explorer_reports_no_job(self):
        window, done = Mock(), Mock()
        window.current = Gio.File.new_for_path(str(self.root))
        window.recent_transfers = []
        Explorer.transfer(window, [self.src.as_uri()], move=True, completed=done)
        done.assert_called_once_with(False)
        self.assertEqual(window.recent_transfers, [(None, str(self.root), [str(self.src)])])
