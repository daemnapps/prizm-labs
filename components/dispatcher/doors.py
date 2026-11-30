"""One function per runner kind. Each returns a result dict:
outcome (ok|limit|auth|failed), text, model, tokens_in, tokens_out, cost_usd, reset_at, error.
Stdlib only, Python 3.9. The run-kit doors are imported lazily."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "run-kit"))

import rest  # noqa: E402

AUTH = re.compile(r"not logged in|log ?in|authenticat|expired|401|403|invalid api key|oauth", re.I)


def result(outcome, text="", model=None, tokens_in=None, tokens_out=None, cost_usd=None, reset_at=None, error=None):
    return {"outcome": outcome, "text": text, "model": model, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "cost_usd": cost_usd, "reset_at": reset_at, "error": (error or "")[:300] or None}


def claude_env(cfg):
    from run_kit import claude_door
    env = dict(claude_door.base_env())
    if cfg.get("config_dir"):
        env["CLAUDE_CONFIG_DIR"] = os.path.expanduser(cfg["config_dir"])
    return env


def claude_model(cfg, job):
    from run_kit import tiers
    return (cfg.get("models") or {}).get(job) or tiers.shared()[job]


def claude(cfg, job, prompt, folder=None, timeout=1800):
    from run_kit import model as rk_model, claude_door, claude_flags
    mdl = claude_model(cfg, job)
    env = claude_env(cfg)
    seen = {}

    def runner(p, m):
        r = subprocess.run([claude_door.binary(), "-p", "--model", m, "--output-format", "json",
                            "--append-system-prompt", rk_model.PURE_TEXT, "--effort", claude_flags.effort()],
                           input=p, capture_output=True, text=True, timeout=timeout, env=env,
                           cwd=folder or os.getcwd())
        raw = (r.stdout or "").strip()
        try:
            d = json.loads(raw)
        except ValueError:
            return (r.returncode or 1, raw, r.stderr or "")
        if not isinstance(d, dict):
            return (r.returncode or 1, raw, r.stderr or "")
        if d.get("is_error"):
            return (1, "", f"{d.get('api_error') or ''} {d.get('result') or ''}".strip())
        u = d.get("usage") or {}
        seen["tin"] = sum(int(u.get(k) or 0) for k in
                          ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        seen["tout"] = int(u.get("output_tokens") or 0)
        seen["cost"] = d.get("total_cost_usd")
        return (0, d.get("result") or "", "")

    try:
        text = rk_model.call(prompt, mdl, label="dispatch-" + job, tries=3, timeout=timeout, runner=runner)
    except rk_model.UsageLimit as e:
        return result("limit", model=mdl, reset_at=rest.parse_reset(str(e)), error=str(e))
    except rk_model.StageFailed as e:
        return result("auth" if AUTH.search(str(e)) else "failed", model=mdl, error=str(e))
    except Exception as e:  # a door never raises
        return result("failed", model=mdl, error=f"{type(e).__name__}: {e}")
    return result("ok", text, mdl, seen.get("tin"), seen.get("tout"), seen.get("cost"))


def _wrap(r, mdl):
    out = result(r.get("outcome") or "failed", r.get("text") or "", r.get("model") or mdl, r.get("tokens_in"),
                 r.get("tokens_out"), r.get("cost_usd"), r.get("reset_at"), r.get("error"))
    return out


def codex(cfg, job, prompt, folder=None, timeout=1800):
    mdl = (cfg.get("models") or {}).get(job) or cfg.get("model")
    try:
        from run_kit import codex_door
        return _wrap(codex_door.run(prompt, model=mdl, cwd=folder, timeout=timeout), mdl)
    except Exception as e:
        return result("failed", model=mdl, error=f"codex door: {type(e).__name__}: {e}")


def openrouter(cfg, job, prompt, folder=None, timeout=300):
    mdl = (cfg.get("models") or {}).get(job) or cfg.get("model")
    try:
        from run_kit import openrouter_door
        return _wrap(openrouter_door.run(prompt, mdl, timeout=timeout), mdl)
    except Exception as e:
        return result("failed", model=mdl, error=f"openrouter door: {type(e).__name__}: {e}")


KINDS = {"claude": claude, "codex": codex, "openrouter": openrouter}


def call(cfg, job, prompt, folder=None):
    """Run one job on one runner (cfg = its runners.json entry)."""
    return KINDS[cfg["kind"]](cfg, job, prompt, folder)


def openrouter_has_key():
    try:
        from run_kit import openrouter_door
        return bool(openrouter_door.check_key())
    except Exception:
        return False


def claude_login(cfg):
    """(signed_in, email) from `claude auth status`. Folder missing -> no call. Never prints a credential."""
    cd = cfg.get("config_dir")
    if cd and not Path(os.path.expanduser(cd)).is_dir():
        return False, None
    try:
        r = subprocess.run([__import__("run_kit.claude_door", fromlist=["x"]).binary(), "auth", "status"],
                           capture_output=True, text=True, timeout=30, env=claude_env(cfg))
        d = json.loads(r.stdout)
        return bool(d.get("loggedIn")), d.get("email")
    except Exception:
        return False, None
