"""The codex and OpenRouter doors, with no real call: the CLI and the network are swapped for fakes.

    python3 test_doors_new.py
"""
import io
import json
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run_kit import codex_door, openrouter_door   # noqa: E402

SUCCESS = "\n".join(json.dumps(x) for x in [
    {"type": "thread.started"}, {"type": "turn.started"},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "ok"}},
    {"type": "turn.completed", "usage": {"input_tokens": 24434, "cached_input_tokens": 8320,
                                         "output_tokens": 5, "reasoning_output_tokens": 2}}])


def cp(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


def codex_run(*results, **kw):
    seq = list(results)
    calls = []

    def fake(cmd, **k):
        calls.append(cmd)
        return seq.pop(0)
    with mock.patch.object(codex_door.claude_door, "codex_binary", return_value="/x/codex"), \
            mock.patch.object(codex_door.subprocess, "run", side_effect=fake), \
            mock.patch.object(codex_door, "_sleep"):
        r = codex_door.run("hi", **kw)
    return r, calls


class CodexTests(unittest.TestCase):
    def test_success(self):
        r, calls = codex_run(cp(0, SUCCESS), model="m1")
        self.assertEqual((r["outcome"], r["text"], r["tokens_in"], r["tokens_out"]), ("ok", "ok", 24434, 7))
        self.assertIsNone(r["cost_usd"])
        self.assertIn("-m", calls[0])

    def test_limit_with_reset(self):
        txt = json.dumps({"type": "error", "message": "You've hit your usage limit. Try again in 2 hours 13 minutes."})
        r, _ = codex_run(cp(1, txt))
        self.assertEqual(r["outcome"], "limit")
        self.assertIsNotNone(r["reset_at"])
        import time
        self.assertAlmostEqual(r["reset_at"] - time.time(), 2 * 3600 + 13 * 60, delta=30)

    def test_auth(self):
        r, _ = codex_run(cp(1, "", "Not logged in. Please run codex login"))
        self.assertEqual(r["outcome"], "auth")

    def test_transient_then_success(self):
        r, calls = codex_run(cp(1, "", "503 service temporarily unavailable"), cp(0, SUCCESS))
        self.assertEqual(r["outcome"], "ok")
        self.assertEqual(len(calls), 2)

    def test_no_binary(self):
        with mock.patch.object(codex_door.claude_door, "codex_binary", return_value=None):
            self.assertEqual(codex_door.run("x")["outcome"], "failed")

    def test_parse_reset(self):
        self.assertEqual(codex_door.parse_reset("try again in 2 hours 13 minutes", now=1000), 1000 + 7980)
        self.assertEqual(codex_door.parse_reset("in 45 minutes", now=0), 2700)
        self.assertEqual(codex_door.parse_reset("in 30s", now=0), 30)
        self.assertIsNone(codex_door.parse_reset("nothing here", now=0))
        import time
        now = time.time()
        t = codex_door.parse_reset("try again at 3:45 PM", now=now)
        self.assertTrue(now < t <= now + 86400 + 1)


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, headers=None):
    return urllib.error.HTTPError("u", code, "x", headers or {}, io.BytesIO(b'{"error":"nope"}'))


def or_run(effect, key="sk-or-SECRETVALUE123"):
    with mock.patch.object(openrouter_door, "_key", return_value=key), \
            mock.patch.object(openrouter_door, "_sleep"), \
            mock.patch.object(openrouter_door.urllib.request, "urlopen", side_effect=effect):
        return openrouter_door.run("hi", "gpt-6-luna")


class OpenRouterTests(unittest.TestCase):
    def ok(self, usage):
        body = json.dumps({"choices": [{"message": {"content": "hello"}}], "usage": usage}).encode()
        return lambda *a, **k: FakeResp(body)

    def test_missing_key(self):
        with mock.patch.object(openrouter_door, "_key", return_value=None), \
                mock.patch.object(openrouter_door.urllib.request, "urlopen") as u:
            r = openrouter_door.run("hi", "gpt-6-luna")
        self.assertEqual(r["outcome"], "auth")
        u.assert_not_called()

    def test_ok_with_cost(self):
        r = or_run(self.ok({"prompt_tokens": 10, "completion_tokens": 20, "cost": 0.0042}))
        self.assertEqual((r["outcome"], r["text"], r["tokens_in"], r["tokens_out"], r["cost_usd"]),
                         ("ok", "hello", 10, 20, 0.0042))

    def test_ok_cost_fallback(self):
        r = or_run(self.ok({"prompt_tokens": 1000000, "completion_tokens": 1000000}))
        self.assertAlmostEqual(r["cost_usd"], 0.6)

    def test_402_limit(self):
        self.assertEqual(or_run(http_error(402))["outcome"], "limit")

    def test_401_auth_no_key_in_error(self):
        r = or_run(http_error(401))
        self.assertEqual(r["outcome"], "auth")
        self.assertNotIn("SECRETVALUE", r["error"])


if __name__ == "__main__":
    unittest.main()
