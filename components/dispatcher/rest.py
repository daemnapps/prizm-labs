"""Resting state and reset-time parsing for the dispatcher. Stdlib only, Python 3.9.

state.json = {runner: {"until": epoch, "why": "limit|sign-in", "said": "<=160 chars", "since": epoch}}
plus a "_signin" cache key (not a runner)."""
import json
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None
try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def runs_dir():
    d = os.environ.get("DISPATCH_RUNS")
    p = Path(d) if d else ROOT / "runs" / "dispatcher"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _state_path():
    return runs_dir() / "state.json"


def load():
    try:
        d = json.loads(_state_path().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


class _Lock:
    def __enter__(self):
        self.f = open(runs_dir() / "state.lock", "w")
        if fcntl:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        if fcntl:
            fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def _write(state):
    p = _state_path()
    tmp = p.with_name("state.json.tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True))
    os.replace(str(tmp), str(p))


def update(key, value):
    """Set one top-level key (None removes it), atomically, under the lock."""
    with _Lock():
        st = load()
        if value is None:
            st.pop(key, None)
        else:
            st[key] = value
        _write(st)


def rest(runner, until, why, said=""):
    update(runner, {"until": float(until), "why": why, "said": (said or "")[:160], "since": time.time()})


def clear(runner):
    update(runner, None)


def resting(runner, now=None):
    now = time.time() if now is None else now
    e = load().get(runner)
    if isinstance(e, dict) and not runner.startswith("_") and e.get("until", 0) > now:
        return e["until"]
    return None


def entry(runner):
    e = load().get(runner)
    return e if isinstance(e, dict) else None


# ---------------------------------------------------------------- reset times

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_TZ = r"(?:\s*\(([A-Za-z_]+(?:/[A-Za-z_+\-0-9]+)+|UTC|GMT)\))?"
_CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)"


def _hour(h, m, ap):
    h = int(h) % 12
    if ap.lower() == "pm":
        h += 12
    return h, int(m or 0)


def _tz(name):
    if name and ZoneInfo:
        try:
            return ZoneInfo(name)
        except Exception:
            return None
    return None


def _now_in(now, tz):
    if tz is not None:
        return datetime.fromtimestamp(now, tz)
    return datetime.fromtimestamp(now).astimezone()


def parse_reset(text, now=None):
    """When the limit lifts, as epoch seconds; None when the text says nothing usable."""
    if not text:
        return None
    now = time.time() if now is None else now
    t = str(text)
    low = t.lower()

    m = re.search(r"\|\s*(\d{9,11})\b", t)
    if m:
        return float(m.group(1))

    m = re.search(r"resets?\s+at\s+(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+\-]\d{2}:?\d{2})?)", t)
    if m:
        s = m.group(1).replace("Z", "+00:00").replace(" ", "T")
        try:
            d = datetime.fromisoformat(s)
            if d.tzinfo is None:
                d = d.astimezone()
            return d.timestamp()
        except ValueError:
            pass

    m = re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(?:at\s+)?" + _CLOCK + _TZ, t, re.I)
    if m and m.group(1).lower() in _MONTHS:
        tz = _tz(m.group(6))
        cur = _now_in(now, tz)
        h, mi = _hour(m.group(3), m.group(4), m.group(5))
        try:
            d = cur.replace(month=_MONTHS[m.group(1).lower()], day=int(m.group(2)), hour=h, minute=mi,
                            second=0, microsecond=0)
            if d.timestamp() <= now:
                d = d.replace(year=d.year + 1)
            return d.timestamp()
        except ValueError:
            pass

    m = re.search(r"\bin\s+(?:(\d+)\s*(?:hours?|hrs?|h)\b)?\s*(?:(?:and\s+)?(\d+)\s*(?:minutes?|mins?|m)\b)?\s*(?:(?:and\s+)?(\d+)\s*(?:seconds?|secs?|s)\b)?", low)
    if m and any(m.group(i) for i in (1, 2, 3)):
        secs = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
        return now + secs

    m = re.search(r"(?:resets?|try again at|again at|at)\s+" + _CLOCK + _TZ, t, re.I)
    if m:
        tz = _tz(m.group(4))
        cur = _now_in(now, tz)
        h, mi = _hour(m.group(1), m.group(2), m.group(3))
        d = cur.replace(hour=h, minute=mi, second=0, microsecond=0)
        if d.timestamp() <= now:
            d = d + timedelta(days=1)
        return d.timestamp()
    return None
