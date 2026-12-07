"""net_retry：429、5xx、連不上先等再打同一個服務；其他錯馬上丟；等待額度用完就丟。

執行：python3 -m unittest tests.test_net_retry
"""
import io, os, sys, unittest, urllib.error
from email.message import Message
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import net_retry        # noqa: E402
import publish_entry    # noqa: E402


def http_err(code, retry_after=None):
    h = Message()
    if retry_after is not None:
        h["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("https://x", code, "err", h, None)


class Opener:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self, req, timeout):
        self.calls += 1
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(r)


class RetryTest(unittest.TestCase):
    def setUp(self):
        net_retry._spent[0] = 0
        self.waits = []

    def call(self, opener, **kw):
        return net_retry.load_json("req", 10, opener=opener, sleep=self.waits.append, **kw)

    def test_429_waits_then_same_service_succeeds(self):
        op = Opener(http_err(429), http_err(429), b'{"ok": 1}')
        self.assertEqual(self.call(op), {"ok": 1})
        self.assertEqual(op.calls, 3)
        self.assertEqual(self.waits, [20, 40])

    def test_retry_after_header_is_honoured_and_capped(self):
        op = Opener(http_err(429, 90), http_err(503, 9999), b"{}")
        self.call(op)
        self.assertEqual(self.waits, [90, 300])

    def test_dns_failure_is_retried(self):
        op = Opener(urllib.error.URLError("[Errno -5] No address"), b"{}")
        self.call(op)
        self.assertEqual(op.calls, 2)

    def test_400_raises_at_once(self):
        op = Opener(http_err(400), b"{}")
        with self.assertRaises(urllib.error.HTTPError):
            self.call(op)
        self.assertEqual((op.calls, self.waits), (1, []))

    def test_gives_up_after_all_delays(self):
        op = Opener(*[http_err(429)] * 5)
        with self.assertRaises(urllib.error.HTTPError):
            self.call(op)
        self.assertEqual(op.calls, 5)
        self.assertEqual(self.waits, list(net_retry.DELAYS))

    def test_shared_budget_stops_waiting(self):
        net_retry._spent[0] = net_retry.BUDGET - 30
        op = Opener(http_err(429), http_err(429), b"{}")
        with self.assertRaises(urllib.error.HTTPError):
            self.call(op)
        self.assertEqual(self.waits, [20])


class WriterFallbackTest(unittest.TestCase):
    """寫稿：llmshare 先在同一個模型上重試，重試成功就不換 gemini-web。"""

    def setUp(self):
        net_retry._spent[0] = 0

    def test_llmshare_429_then_ok_does_not_fall_back(self):
        op = Opener(http_err(429), '{"choices": [{"message": {"content": "稿"}}]}'.encode())
        env = {"LLMSHARE_API_KEY": "k", "GEMINI_API_KEY": "g"}
        with mock.patch.dict(os.environ, env), \
             mock.patch("urllib.request.urlopen", op), mock.patch("time.sleep"), \
             mock.patch.object(publish_entry, "gemini_web_text") as web:
            self.assertEqual(publish_entry.gemini_text("p"), "稿")
        web.assert_not_called()
        self.assertEqual(op.calls, 2)

    def test_falls_back_only_after_retries_run_out(self):
        op = Opener(*[http_err(429)] * 5)
        env = {"LLMSHARE_API_KEY": "k", "GEMINI_API_KEY": "g"}
        with mock.patch.dict(os.environ, env), \
             mock.patch("urllib.request.urlopen", op), mock.patch("time.sleep"), \
             mock.patch.object(publish_entry, "gemini_web_text", return_value="備用稿") as web:
            self.assertEqual(publish_entry.gemini_text("p"), "備用稿")
        self.assertEqual(op.calls, 5)
        web.assert_called_once()


if __name__ == "__main__":
    unittest.main()
