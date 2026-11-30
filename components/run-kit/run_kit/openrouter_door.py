"""One OpenRouter chat call through Prizm's own key: prompt in, text, token counts and cost out.

The dispatcher's cheap runner. The model comes from components/models/models.json (its OpenRouter
id, default length, per-million rates); the key comes only through components/keys/loader.py.
It never raises: the answer is a plain dict whose `outcome` is ok, limit (out of credit or rate
limited), auth (no key, or the key is refused) or failed. Passing trouble (5xx, timeout) is retried here.

    from run_kit import openrouter_door
    r = openrouter_door.run(prompt, "gpt-6-luna")      # r["outcome"], r["text"], r["cost_usd"] ...

Stdlib only. The key is never printed, logged or put in an error.
"""
import importlib.util
import json
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://openrouter.ai/api/v1/chat/completions"
KEY_NAME = "OPENROUTER_API_KEY"
_LOADER = Path(__file__).resolve().parents[2] / "keys" / "loader.py"
_MODELS = Path(__file__).resolve().parents[2] / "models" / "models.json"


def _key(name):
    """One key through the shared loader; None when it is not there."""
    try:
        spec = importlib.util.spec_from_file_location("_door_keys_loader", _LOADER)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        v = mod.key(name, required=False)
    except Exception:
        return None
    return (v or "").strip() or None


def _sleep(s):
    time.sleep(s)


def check_key():
    """True when Prizm holds an OpenRouter key."""
    return bool(_key(KEY_NAME))


def _entry(model_id):
    try:
        data = json.loads(_MODELS.read_text())
    except Exception:
        return None
    for e in data.get("models", []):
        if e.get("id") == model_id or model_id in (e.get("aliases") or []):
            return e
    return None


def _scrub(s, key=None):
    s = s or ""
    if key:
        s = s.replace(key, "[key]")
    s = re.sub(r"(sk-[A-Za-z0-9_\-]{8,})", "[key]", s)
    return " ".join(s.split())[:300]


def _result(outcome, text="", model=None, tin=None, tout=None, cost=None, reset=None, error="", key=None):
    return {"outcome": outcome, "text": text, "model": model, "tokens_in": tin, "tokens_out": tout,
            "cost_usd": cost, "reset_at": reset, "error": _scrub(error, key)}


def _retry_after(headers):
    try:
        v = headers.get("Retry-After") if headers else None
        if v is None and headers:
            v = headers.get("X-RateLimit-Reset")
        if v is None:
            return None
        n = float(v)
        return n if n > 1e9 else time.time() + n      # epoch, or seconds from now
    except Exception:
        return None


def run(prompt, model_id, timeout=300, max_tokens=None, tries=3):
    """One answer from an OpenRouter model filed in models.json. Returns dict(outcome, text, model, tokens_in,
    tokens_out, cost_usd, reset_at, error)."""
    e = _entry(model_id)
    if not e:
        return _result("failed", model=model_id, error=f"{model_id} is not in models.json")
    if e.get("transport") != "api" or e.get("key_env") != KEY_NAME:
        return _result("failed", model=model_id, error=f"{model_id} is not an OpenRouter api model")
    key = _key(KEY_NAME)
    if not key:
        return _result("auth", model=model_id, error="OPENROUTER_API_KEY is not in Prizm's .env")
    body = json.dumps({"model": e["vendor_id"], "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens or e.get("default_max_tokens") or 4096,
                       "usage": {"include": True}}).encode()
    last = _result("failed", model=model_id, error="no answer")
    rate_tried = False
    attempt = 0
    while attempt < max(1, tries):
        attempt += 1
        req = urllib.request.Request(URL, data=body, method="POST", headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            d = json.loads(raw.decode("utf-8", "replace"))
        except urllib.error.HTTPError as err:
            code = err.code
            try:
                said = err.read().decode("utf-8", "replace")
            except Exception:
                said = ""
            if code in (401, 403):
                return _result("auth", model=model_id, error=f"HTTP {code} {said}", key=key)
            if code == 402:
                return _result("limit", model=model_id, error=f"HTTP 402 out of credit {said}", key=key)
            if code == 429:
                ra = _retry_after(getattr(err, "headers", None))
                if ra or rate_tried:
                    return _result("limit", model=model_id, reset=ra, error=f"HTTP 429 {said}", key=key)
                rate_tried = True
                last = _result("limit", model=model_id, error=f"HTTP 429 {said}", key=key)
                _sleep(5)
                attempt -= 1 if attempt >= tries else 0     # the one extra try is not charged against a last retry
                continue
            last = _result("failed", model=model_id, error=f"HTTP {code} {said}", key=key)
            if code >= 500 and attempt < tries:
                _sleep(10 * attempt)
                continue
            return last
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as err:
            last = _result("failed", model=model_id, error=f"connection trouble: {type(err).__name__}", key=key)
            if attempt < tries:
                _sleep(10 * attempt)
                continue
            return last
        except Exception as err:
            return _result("failed", model=model_id, error=f"bad reply: {type(err).__name__}", key=key)
        try:
            text = d["choices"][0]["message"]["content"] or ""
        except Exception:
            text = ""
        u = d.get("usage") or {}
        tin, tout = u.get("prompt_tokens"), u.get("completion_tokens")
        cost = u.get("cost")
        if cost is None and (tin is not None or tout is not None):
            c = e.get("cost") or {}
            try:
                cost = ((tin or 0) * float(c["usd_per_1m_input"]) + (tout or 0) * float(c["usd_per_1m_output"])) / 1e6
            except Exception:
                cost = None
        if not text.strip():
            return _result("failed", model=model_id, tin=tin, tout=tout, cost=cost,
                           error=_scrub(json.dumps(d.get("error") or "empty answer")), key=key)
        return _result("ok", text, model_id, tin, tout, cost)
    return last
