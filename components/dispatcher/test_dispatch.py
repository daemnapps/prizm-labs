import json
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(HERE))
import dispatch  # noqa: E402
import doors  # noqa: E402
import rest  # noqa: E402


def ok(text="hi"):
    return doors.result("ok", text, "m", 10, 5, 0.01)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"DISPATCH_RUNS": self.tmp.name})
        self.env.start()
        self.calls = []
        self.script = {}
        p1 = mock.patch.object(doors, "call", self.fake_call)
        p2 = mock.patch.object(dispatch, "signed_in", lambda n, c, fresh=False: (True, n + "@x"))
        p3 = mock.patch.object(doors, "openrouter_has_key", lambda: True)
        for p in (p1, p2, p3):
            p.start()
            self.addCleanup(p.stop)
        self.cfg = dispatch.config()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def name_of(self, cfg):
        for n, c in self.cfg["runners"].items():
            if c is cfg or c == cfg:
                return n

    def fake_call(self, cfg, job, prompt, folder=None):
        n = self.name_of(cfg)
        self.calls.append(n)
        return self.script.get(n, ok(n))

    def lines(self):
        out = []
        for p in Path(self.tmp.name).glob("*.jsonl"):
            out += [json.loads(l) for l in p.read_text().splitlines()]
        return out


class Routing(Base):
    def test_order_per_job(self):
        for job, first in (("designs", "claude-1"), ("checks", "claude-2"), ("reads", "codex")):
            self.calls.clear()
            r = dispatch.dispatch(job, "p")
            self.assertEqual((r["result"], r["runner"], self.calls), ("ok", first, [first]))
            self.assertEqual(r["text"], first)

    def test_limit_then_next(self):
        reset = time.time() + 7200
        self.script["claude-2"] = doors.result("limit", reset_at=reset, error="resets 3pm")
        r = dispatch.dispatch("checks", "p")
        self.assertEqual((r["runner"], self.calls), ("claude-1", ["claude-2", "claude-1"]))
        self.assertAlmostEqual(rest.resting("claude-2"), reset, delta=1)
        self.assertEqual(rest.entry("claude-2")["why"], "limit")

    def test_limit_without_reset_uses_default(self):
        self.script["claude-2"] = doors.result("limit")
        dispatch.dispatch("checks", "p")
        self.assertAlmostEqual(rest.resting("claude-2") - time.time(), 3600, delta=5)

    def test_auth_rests_auth_minutes(self):
        self.script["claude-2"] = doors.result("auth", error="not logged in")
        dispatch.dispatch("checks", "p")
        self.assertAlmostEqual(rest.resting("claude-2") - time.time(), 360 * 60, delta=5)
        self.assertEqual(rest.entry("claude-2")["why"], "sign-in")

    def test_failure_stops(self):
        self.script["claude-2"] = doors.result("failed", error="bad")
        r = dispatch.dispatch("checks", "p")
        self.assertEqual((r["result"], self.calls), ("failed", ["claude-2"]))
        self.assertIsNone(rest.resting("claude-2"))

    def test_resting_skipped(self):
        rest.rest("claude-2", time.time() + 600, "limit")
        r = dispatch.dispatch("checks", "p")
        self.assertEqual((r["runner"], self.calls), ("claude-1", ["claude-1"]))
        self.assertEqual(self.lines()[0]["result"], "skipped-resting")

    def test_forced_limit(self):
        r = dispatch.dispatch("checks", "p", force_limit=("claude-2",))
        self.assertEqual((r["runner"], self.calls), ("claude-1", ["claude-1"]))
        self.assertIsNone(rest.resting("claude-2"))
        self.assertNotIn("claude-2", rest.load())
        self.assertEqual(self.lines()[0]["result"], "limit (forced)")

    def test_none(self):
        r = dispatch.dispatch("none", "p")
        self.assertEqual((r["result"], self.calls), ("no-model", []))
        self.assertEqual(self.lines()[0]["result"], "no-model")
        self.assertEqual(dispatch.main(["run", "--job", "none", "--prompt", "x"]), 0)

    def test_all_out(self):
        for n in ("designs",):
            pass
        rest.rest("claude-1", time.time() + 100, "limit")
        self.script["claude-2"] = doors.result("limit")
        r = dispatch.dispatch("designs", "p")
        self.assertEqual(r["result"], "no-runner")
        self.assertIsNotNone(r["until"])
        self.assertEqual(dispatch.main(["run", "--job", "designs", "--prompt", "x"]), 3)

    def test_not_signed_in_skipped_without_call(self):
        with mock.patch.object(dispatch, "signed_in", lambda n, c, fresh=False: (n != "claude-2", None)):
            r = dispatch.dispatch("checks", "p")
        self.assertEqual((r["runner"], self.calls), ("claude-1", ["claude-1"]))
        self.assertEqual(self.lines()[0]["result"], "skipped-no-login")

    def test_log_line_fields(self):
        self.script["claude-2"] = doors.result("limit")
        dispatch.dispatch("checks", "prompt!", card="slug")
        ls = self.lines()
        self.assertEqual([l["runner"] for l in ls], ["claude-2", "claude-1"])
        self.assertEqual([l["result"] for l in ls], ["limit", "ok"])
        for k in ("time", "card", "job", "runner", "model", "tokens_in", "tokens_out", "cost_usd",
                  "subscription", "result", "seconds", "prompt_chars", "chars_out", "error"):
            self.assertIn(k, ls[1])
        self.assertEqual(ls[1]["card"], "slug")
        self.assertEqual(ls[1]["prompt_chars"], 7)
        self.assertNotIn("prompt!", json.dumps(ls))
        self.assertTrue(ls[1]["subscription"])


class Status(Base):
    def test_counts(self):
        dispatch.dispatch("reads", "p")
        dispatch.dispatch("reads", "p")
        self.script["codex"] = doors.result("limit")
        dispatch.dispatch("reads", "p")
        c = dispatch.today_counts()
        self.assertEqual(c["codex"]["runs"], 3)
        self.assertEqual(c["codex"]["ok"], 2)
        self.assertEqual(c["codex"]["tokens"], 30)
        self.assertEqual(c["claude-2"]["runs"], 1)
        self.assertEqual(dispatch.main(["status"]), 0)
        self.assertEqual(dispatch.main(["dry"]), 0)


class ParseReset(unittest.TestCase):
    NOW = datetime(2026, 11, 30, 10, 0).astimezone().timestamp()

    def at(self, text):
        r = rest.parse_reset(text, self.NOW)
        return None if r is None else datetime.fromtimestamp(r)

    def test_relative(self):
        self.assertEqual(rest.parse_reset("try again in 2 hours 13 minutes", self.NOW), self.NOW + 7980)
        self.assertEqual(rest.parse_reset("in 45 minutes", self.NOW), self.NOW + 2700)
        self.assertEqual(rest.parse_reset("in 30s", self.NOW), self.NOW + 30)

    def test_clock_local(self):
        d = self.at("resets 3pm")
        self.assertEqual((d.day, d.hour, d.minute), (30, 15, 0))
        d = self.at("resets 3:30pm")
        self.assertEqual((d.day, d.hour, d.minute), (30, 15, 30))
        d = self.at("try again at 3:45 PM")
        self.assertEqual((d.hour, d.minute), (15, 45))

    def test_past_clock_is_tomorrow(self):
        d = self.at("resets 9am")
        self.assertEqual((d.day, d.hour), (1, 9))

    def test_zone(self):
        r = rest.parse_reset("resets 2am (Asia/Bangkok)", self.NOW)
        self.assertTrue(self.NOW < r <= self.NOW + 86400)
        if rest.ZoneInfo:
            from datetime import timezone
            d = datetime.fromtimestamp(r, timezone.utc)
            self.assertEqual(d.hour, 19)  # 2am +07

    def test_month_day(self):
        r = rest.parse_reset("You've hit your weekly limit · resets Dec 4 at 12am (Asia/Saigon)", self.NOW)
        if rest.ZoneInfo:
            from datetime import timezone
            d = datetime.fromtimestamp(r, timezone.utc)
            self.assertEqual((d.month, d.day, d.hour), (12, 3, 17))
        self.assertGreater(r, self.NOW)

    def test_past_month_day_next_year(self):
        d = self.at("resets Jan 2 at 1am")
        self.assertEqual((d.year, d.month), (2027, 1))
        d = self.at("resets Nov 2 at 1am")
        self.assertEqual(d.year, 2027)

    def test_iso_and_epoch_and_none(self):
        r = rest.parse_reset("resets at 2026-12-04T00:00:00Z", self.NOW)
        self.assertEqual(datetime.utcfromtimestamp(r), datetime(2026, 12, 4))
        self.assertEqual(rest.parse_reset("rate limited|1767225600", self.NOW), 1767225600)
        self.assertIsNone(rest.parse_reset("nothing here", self.NOW))


if __name__ == "__main__":
    unittest.main()


class SignIn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"DISPATCH_RUNS": self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_signed_out_answer_is_not_cached(self):
        answers = [{"ok": False, "email": None, "expires": None, "token": False},
                   {"ok": True, "email": "b@x", "expires": "2026-12-29T09:09:23.749Z", "token": False}]
        with mock.patch.object(doors, "claude_login", lambda cfg: answers.pop(0)):
            self.assertEqual(dispatch.signed_in("claude-2", {"kind": "claude"}), (False, None))
            self.assertEqual(dispatch.signed_in("claude-2", {"kind": "claude"}), (True, "b@x"))   # asked again
            self.assertEqual(dispatch.signed_in("claude-2", {"kind": "claude"}), (True, "b@x"))   # cached now
            self.assertIn("sign-in ends", dispatch.signin_note("claude-2", {"kind": "claude"}))

    def test_token_note_and_env(self):
        tok = "sk-ant-oat01-" + "A" * 90
        with mock.patch.object(doors, "long_life_token", lambda cfg: tok):
            env = doors.claude_env({"kind": "claude", "token_key": "X"})
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], tok)
        with mock.patch.object(doors, "claude_login", lambda cfg: {"ok": True, "email": "a", "expires": None, "token": True}):
            self.assertEqual(dispatch.signin_note("claude-1", {"kind": "claude"}), "long-life token")

    def test_token_from_screen(self):
        tok = "sk-ant-oat01-" + "Ab3_-" * 20
        one = "\x1b[32mYour token:\x1b[0m\r\n" + tok + "\r\n\r\nStore this token securely.\r\n"
        self.assertEqual(doors.token_candidates(one), [tok])
        wrapped = "\x1b[1m" + tok[:80] + "\x1b[0m\r\n" + tok[80:] + "\r\n\r\nStore this token\r\n"
        self.assertEqual(doors.token_candidates(wrapped)[0], tok)
        self.assertEqual(doors.token_candidates("no token here"), [])

    def test_save_key_replaces_line_owner_only(self):
        p = Path(self.tmp.name) / ".env"
        p.write_text("A=1\nCLAUDE_2_OAUTH_TOKEN=\nB=2\n")
        dispatch.save_key("CLAUDE_2_OAUTH_TOKEN", "sk-ant-oat01-x", env_file=str(p))
        self.assertEqual(p.read_text(), "A=1\nCLAUDE_2_OAUTH_TOKEN=sk-ant-oat01-x\nB=2\n")
        self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")
