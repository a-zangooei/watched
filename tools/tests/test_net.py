"""Connection errors are explained briefly, never include the URL, and tests do not hang."""
import socket
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from medialookup import net, providers as prov  # noqa: E402
from medialookup.config import Config  # noqa: E402
from medialookup.menus import test_connections  # noqa: E402
from medialookup.ui import UI  # noqa: E402


class NetTests(unittest.TestCase):
    def setUp(self):
        self.orig = urllib.request.urlopen
        self.sleep = net.time.sleep
        net.time.sleep = lambda s: None
        self.calls = 0

    def tearDown(self):
        urllib.request.urlopen = self.orig
        net.time.sleep = self.sleep
        net.QUICK["on"] = False

    def fail_with(self, exc):
        def f(*a, **k):
            self.calls += 1
            raise exc
        urllib.request.urlopen = f

    def message(self):
        with self.assertRaises(net.NetError) as c:
            net.request_json("https://api.themoviedb.org/3/x", params={"api_key": "SECRETKEY"})
        return str(c.exception)

    def test_timeout_is_explained_and_not_retried(self):
        self.fail_with(urllib.error.URLError(TimeoutError()))
        msg = self.message()
        self.assertIn("timed out", msg)
        self.assertIn("VPN", msg)
        self.assertNotIn("SECRETKEY", msg)
        self.assertEqual(self.calls, 1)

    def test_dns_and_refused(self):
        self.fail_with(urllib.error.URLError(socket.gaierror(-2, "x")))
        self.assertIn("DNS lookup failed", self.message())
        self.fail_with(urllib.error.URLError(ConnectionRefusedError()))
        self.assertIn("connection refused", self.message())

    def test_http_401_names_the_key(self):
        self.fail_with(urllib.error.HTTPError("u", 401, "x", {}, None))
        self.assertIn("API key was rejected", self.message())

    def test_connection_tests_report_time_and_reason(self):
        self.fail_with(urllib.error.URLError(TimeoutError()))
        cfg = Config(Path(tempfile.mkdtemp()) / "c.json", env={})
        cfg.set_key("tmdb", "k" * 32)
        out = []
        ui = UI(input_fn=lambda p="": "0", print_fn=out.append)
        test_connections(ui, cfg, prov.build(cfg))
        text = "\n".join(out)
        self.assertIn("Testing", text)
        self.assertRegex(text, r"tmdb: FAILED \(\d+\.\ds\) - api.themoviedb.org: timed out")
        self.assertIn("failed", text)
        self.assertFalse(net.QUICK["on"])


if __name__ == "__main__":
    unittest.main()
