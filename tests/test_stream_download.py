from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch


USR = Path(__file__).resolve().parents[1] / "system_files/usr"
WEB = USR / "share/firox/stream-web"
serve = runpy.run_path(str(USR / "bin/firox-stream"))["Host"].serve_web


class AndroidDownloadTests(unittest.TestCase):
    def request(self, method, path, enabled=True):
        host, raw = Mock(), Mock()
        sock = host.tls.wrap_socket.return_value
        sock.recv.return_value = f"{method} {path} HTTP/1.1\r\nHost: example\r\n\r\n".encode()
        with patch.dict(serve.__globals__, WEB_DIR=str(WEB), keepalive=Mock(),
                        load_conf=lambda: {"web": enabled}):
            serve(host, raw, "127.0.0.1")
        return sock.sendall.call_args.args[0].split(b"\r\n\r\n", 1)

    def test_download_and_head_match_bundled_apk(self):
        apk = (WEB / "firox-stream.apk").read_bytes()
        headers, body = self.request("GET", "/firox-stream.apk")
        self.assertEqual(body, apk)
        self.assertIn(b"200 OK", headers)
        self.assertIn(b"application/vnd.android.package-archive", headers)
        self.assertIn(b'attachment; filename="firox-stream.apk"', headers)
        self.assertIn(f"Content-Length: {len(apk)}\r\n".encode(), headers)
        self.assertEqual(self.request("HEAD", "/firox-stream.apk"), [headers, b""])

    def test_web_download_requires_web_to_be_enabled(self):
        headers, _ = self.request("GET", "/firox-stream.apk", enabled=False)
        self.assertIn(b"403 Forbidden", headers)
