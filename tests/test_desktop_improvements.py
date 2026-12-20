import contextlib
import io
import json
from pathlib import Path
import runpy
import socket
import ssl
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch


USR = Path(__file__).resolve().parents[1] / "system_files/usr"
sys.path.insert(0, str(USR / "lib/firox/python"))


class DesktopImprovements(unittest.TestCase):
    def test_diagnostic_serves_real_https_apk(self):
        stream = runpy.run_path(str(USR / "bin/firox-stream"))
        report = stream["connection_report"]
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as listener, patch.dict(
                report.__globals__, CERT_DIR=tmp, WEB_DIR=str(USR / "share/firox/stream-web"),
                load_conf=lambda: {"web": True}, control=lambda _: {"port": 48300}):
            cert, key, _ = stream["ensure_cert"]()
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            host = SimpleNamespace(tls=tls, last_apk_request=None)
            serve = stream["Host"].serve_web
            worker = threading.Thread(target=lambda: serve(host, listener.accept()[0], "127.0.0.1"))
            worker.start()
            try:
                result = report({"web": True, "web_port": listener.getsockname()[1]})
                self.assertIn("48300", result)
                self.assertIn("APK available over local HTTPS", result)
                self.assertIsNone(host.last_apk_request)
            finally:
                listener.shutdown(socket.SHUT_RDWR)
                worker.join(3)

    def test_display_rollback_does_not_request_zero_hertz(self):
        revert = runpy.run_path(str(USR / "bin/firox-displays"))["revert_layout"]
        saved = dict(enabled=True, x=0, y=0, scale=1, transform="normal", refresh=0, width=800, height=600)
        send = Mock(return_value=True)
        with patch.dict(revert.__globals__, wlr_randr=send):
            self.assertTrue(revert({"A": saved}, {"A": dict(saved, scale=2)}))
        send.assert_called_once_with(["--output", "A", "--on", "--pos", "0,0", "--scale", "1",
                                      "--transform", "normal"])

    def test_update_reminder_fires_once_for_same_deployment(self):
        status = runpy.run_path(str(USR / "bin/firox-updates"))["status"]
        with tempfile.TemporaryDirectory() as tmp:
            reminder = Path(tmp) / "reminder"
            notified = Path(tmp) / "notified"
            notified.write_text("new")
            reminder.write_text(json.dumps({"update": "new", "after": 20}))
            notify = Mock()
            with patch.dict(status.__globals__, STATE=tmp, REMINDER=reminder, NOTIFIED=notified,
                            detached=notify, state=lambda: ({"version": "1"}, {"checksum": "new"}, None)), \
                    contextlib.redirect_stdout(io.StringIO()), patch("time.time", side_effect=[10, 21]):
                status()
                notify.assert_not_called()
                status()
                status()
                notify.assert_called_once()

    def test_temporary_restore_preserves_original_and_backup(self):
        restore = runpy.run_path(str(USR / "bin/firox-backup"))["temporary_restore"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime, backup = root / "runtime", root / "backup"
            runtime.mkdir()
            backup.mkdir()
            original = root / "report.txt"
            original.write_text("current")
            saved = backup / original.name
            saved.write_text("from backup")
            copy = Path(restore(saved, runtime))
            self.assertTrue(copy.is_relative_to(runtime))
            self.assertEqual(copy.read_text(), "from backup")
            copy.write_text("opened and edited")
            self.assertEqual(original.read_text(), "current")
            self.assertEqual(saved.read_text(), "from backup")
