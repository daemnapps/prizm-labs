"""One `codex exec` call on this Mac's Codex login: prompt in, text and token counts out.

The dispatcher's codex runner. Read-only sandbox, nothing kept, the plain environment
claude_door hands every CLI. It never raises: the answer is a plain dict whose `outcome`
is ok, limit (usage limit, with the reset time when the CLI says it), auth (not signed in)
or failed. A passing hiccup (overloaded, timeout, 5xx) is retried here, never by the caller.

    from run_kit import codex_door
    r = codex_door.run(prompt, cwd=folder)       # r["outcome"], r["text"], r["tokens_in"] ...

Stdlib only. No credential value is read, printed or put in an error.
"""
import importlib.util
import json
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    from . import claude_door
except Exception:                      # loaded by path
    _spec = importlib.util.spec_from_file_location("_codex_door_claude_door", Path(__file__).with_name("claude_door.py"))
    claude_door = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(claude_door)

LIMIT = re.compile(r"usage limit|rate limit reached|quota|hit your limit", re.I)
AUTH = re.compile(r"not logged in|logged out|log ?in (?:first|again|required)|login required|unauthori|authenticat|\b401\b|\b403\b|codex login", re.I)
TRANSIENT = re.compile(r"overloaded|timeout|timed out|502|503|529|connection|temporarily", re.I)


def _sleep(s):
    time.sleep(s)


def parse_reset(text, now=None):
    """When a usage limit lifts, as epoch seconds, from the CLI's own words; None if it names no time.
    'try again in 2 hours 13 minutes', 'in 45 minutes', 'in 30s', 'try again at 3:45 PM', 'resets 3pm'."""
    now = time.time() if now is None else now
    t = text or ""
    m = re.search(r"\bin\s+((?:\d+\s*(?:days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b[\s,and]*)+)", t, re.I)
    if m:
        secs = 0
        for n, unit in re.findall(r"(\d+)\s*([a-z]+)", m.group(1), re.I):
            u = unit.lower()[0]
            secs += int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}.get(u, 0)
        if secs:
            return now + secs
    m = re.search(r"(?:at|resets(?:\s+at)?)\s+(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)", t, re.I)
    if m:
        h, mi = int(m.group(1)) % 12, int(m.group(2) or 0)
        if m.group(3).lower().startswith("p"):
            h += 12
        base = datetime.fromtimestamp(now)
        when = base.replace(hour=h, minute=mi, second=0, microsecond=0)
        if when.timestamp() <= now:
            when += timedelta(days=1)
        return when.timestamp()
    return None


def _scrub(s):
    s = re.sub(r"(sk-[A-Za-z0-9_\-]{8,})", "[key]", s or "")
    return " ".join(s.split())[:300]


def _parse(stdout):
    """(last agent message, usage dict, error texts) from codex's JSONL, tolerant of shape."""
    msg, usage, errs = "", {}, []
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        item = ev.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message" and item.get("text"):
            msg = item["text"]
        if isinstance(ev.get("usage"), dict):
            usage = ev["usage"]
        if ev.get("type") == "error" and ev.get("message"):
            errs.append(str(ev["message"]))
        err = ev.get("error")
        if isinstance(err, dict) and err.get("message"):
            errs.append(str(err["message"]))
        elif isinstance(err, str) and err:
            errs.append(err)
    return msg, usage, errs


def _result(outcome, text="", model=None, tin=None, tout=None, reset=None, error=""):
    return {"outcome": outcome, "text": text, "model": model, "tokens_in": tin, "tokens_out": tout,
            "cost_usd": None, "reset_at": reset, "error": _scrub(error)}


def run(prompt, model=None, cwd=None, timeout=1800, tries=3):
    """One text answer from Codex. Returns dict(outcome, text, model, tokens_in, tokens_out, cost_usd=None,
    reset_at, error). A subscription is never priced, so cost_usd is always None."""
    exe = claude_door.codex_binary()
    if not exe:
        return _result("failed", model=model, error="no codex here")
    last = _result("failed", model=model, error="codex did not answer")
    for attempt in range(1, max(1, tries) + 1):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "answer.txt"
            cmd = [exe, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "--json", "-o", str(out)]
            if model:
                cmd += ["-m", model]
            if cwd:
                cmd += ["-C", str(cwd)]
            cmd.append("-")
            env = {**claude_door.base_env(), "CODEX_HOME": str(Path.home() / ".codex")}
            try:
                r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                                   cwd=tmp, env=env)
            except subprocess.TimeoutExpired:
                last = _result("failed", model=model, error="codex timed out")
                if attempt < tries:
                    _sleep(10 * attempt)
                    continue
                return last
            except Exception as e:
                return _result("failed", model=model, error=f"codex could not start: {type(e).__name__}")
            try:
                answer = out.read_text() if out.is_file() else ""
            except Exception:
                answer = ""
        msg, usage, errs = _parse(r.stdout)
        text = (answer or msg or "").strip()
        tin = usage.get("input_tokens")
        tout = None
        if usage:
            tout = int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_output_tokens") or 0)
        if r.returncode == 0 and text and not errs:
            return _result("ok", text, model, tin, tout)
        if r.returncode == 0 and text:      # an error event beside a real answer: the answer stands
            return _result("ok", text, model, tin, tout)
        said = " ".join(errs + [r.stderr or ""]).strip()
        if r.returncode == 0 and not said:
            said = "codex returned an empty answer"
            return _result("failed", model=model, tin=tin, tout=tout, error=said)
        if LIMIT.search(said):
            return _result("limit", model=model, tin=tin, tout=tout, reset=parse_reset(said), error=said)
        if AUTH.search(said):
            return _result("auth", model=model, tin=tin, tout=tout, error=said)
        last = _result("failed", model=model, tin=tin, tout=tout, error=said or f"codex exit {r.returncode}")
        if TRANSIENT.search(said) and attempt < tries:
            _sleep(10 * attempt)
            continue
        return last
    return last
