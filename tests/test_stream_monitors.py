import runpy
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


STREAM = runpy.run_path(str(Path(__file__).resolve().parents[1] / "system_files/usr/bin/firox-stream"))
Session = STREAM["Session"]


def monitor(name, x):
    return dict(name=name, enabled=True, x=x, y=0, width=100, height=100)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.host = Mock(session_lock=threading.RLock())
        self.host.capture_ready = threading.Condition(self.host.session_lock)
        self.session = Session(self.host)
        self.outputs = [monitor("A", 0), monitor("B", 100)]
        monitors = SimpleNamespace(outputs=lambda: self.outputs, main_name=lambda _: "A")
        self.enterContext(patch.dict(sys.modules, firox_monitors=monitors))

    def test_startup_falls_back_and_reports_active_display(self):
        cap = Mock()
        self.host.open_capture.side_effect = [RuntimeError("busy"), (cap, None, True)]
        with patch.dict(Session.start.__globals__, _load=lambda *_: {"viewer": "B"},
                        screen_locked=Mock(), wake_screen=Mock(), keep_awake=Mock(),
                        Injector=Mock(), Gamepads=Mock()), patch("time.sleep"), patch.object(threading.Thread, "start"):
            self.session.start({}, "viewer")
        self.assertEqual([call.args[2] for call in self.host.open_capture.call_args_list], ["B", "A"])
        self.assertEqual(self.session.output, "A")
        self.assertIn("Viewing A", self.session.startup_notice)

    def test_layout_refresh_without_capture_restart(self):
        session = self.session
        session.output = "B"
        session.monitors = ["A", "B"]
        injector = STREAM["Injector"].__new__(STREAM["Injector"])
        injector.geometry("B", self.outputs)
        self.assertEqual(injector.map, (0.5, 0, 0.5, 1))
        self.outputs[0]["x"] = 200
        session.injector = injector
        session.capture = Mock(broken=threading.Event())
        session.requested_output = ("B", "viewer")
        session.next_monitor.set()
        with patch.object(session.next_monitor, "wait", side_effect=[True, StopIteration]):
            with self.assertRaises(StopIteration):
                session.supervise()
        self.assertEqual(injector.map, (0, 0, 0.5, 1))
        self.host.open_capture.assert_not_called()

    def test_disconnect_during_replacement_discards_late_capture(self):
        session = self.session
        session.output = "A"
        session.conf = {}
        session.capture = Mock(broken=threading.Event())
        session.next_monitor.set()
        entered, finish = threading.Event(), threading.Event()
        replacement = Mock()

        def open_capture(*_):
            entered.set()
            finish.wait(3)
            return replacement, "portal", True

        self.host.open_capture.side_effect = open_capture
        with patch.dict(Session.stop.__globals__, keep_awake=Mock(), CHOOSER_HINT="/dev/null/missing"):
            worker = threading.Thread(target=session.supervise)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(self.host.session_lock.acquire(timeout=1))
                try:
                    session.stop()
                finally:
                    self.host.session_lock.release()
            finally:
                finish.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertIsNone(session.capture)
        self.host.close_capture.assert_called_with(replacement, "portal")
        replacement.start_audio.assert_not_called()
