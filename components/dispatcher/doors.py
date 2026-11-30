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


def _loader():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_dispatch_keys_loader", HERE.parent / "keys" / "loader.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def long_life_token(cfg):
    """The runner's long-life token (`claude setup-token`) from Prizm's key loader, or None. Never printed."""
    name = cfg.get("token_key")
    if not name:
        return None
    try:
        v = (_loader().key(name, required=False) or "").strip()
    except Exception:
        return None
    return v if v.startswith("sk-ant-oat") else None


def claude_env(cfg):
    """The plain environment for one claude runner: its own config folder, and its long-life token when Prizm
    holds one (a token outlives the browser sign-in, so unattended runs keep going)."""
    from run_kit import claude_door
    env = dict(claude_door.base_env())
    if cfg.get("config_dir"):
        env["CLAUDE_CONFIG_DIR"] = os.path.expanduser(cfg["config_dir"])
    tok = long_life_token(cfg)
    if tok:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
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
    """{"ok", "email", "expires", "token"} from `claude auth status` under the runner's own config folder (the
    credential itself sits in the Keychain or a token; only the CLI can tell). Folder missing -> no call."""
    cd = cfg.get("config_dir")
    tok = bool(long_life_token(cfg))
    if cd and not Path(os.path.expanduser(cd)).is_dir():
        return {"ok": False, "email": None, "expires": None, "token": tok}
    try:
        r = subprocess.run([__import__("run_kit.claude_door", fromlist=["x"]).binary(), "auth", "status"],
                           capture_output=True, text=True, timeout=30, env=claude_env(cfg))
        d = json.loads(r.stdout)
        return {"ok": bool(d.get("loggedIn")), "email": d.get("email"),
                "expires": None if tok else d.get("loginExpiresAt"), "token": tok}
    except Exception:
        return {"ok": False, "email": None, "expires": None, "token": tok}


TOKEN = re.compile(r"sk-ant-oat\d*-[A-Za-z0-9_\-]{20,}")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]")


def token_candidates(screen):
    """Long-life tokens a recorded `claude setup-token` screen may hold, likeliest first: the token as printed on
    one line, and (when the terminal wrapped it) joined with the lines that continue it. Colour codes removed."""
    text = ANSI.sub("", screen or "").replace("\r", "")
    i = text.find("sk-ant-oat")
    if i < 0:
        return []
    lines = text[i:].split("\n")
    first = re.match(r"[A-Za-z0-9_\-]*", lines[0]).group(0)
    out, tok = [], first
    for line in lines[1:]:
        piece = line.strip()
        if not piece or not re.fullmatch(r"[A-Za-z0-9_\-]+", piece):
            break
        tok += piece
        out.append(tok)
    out = sorted(set(out), key=len, reverse=True) + [first]
    return [t for t in out if TOKEN.fullmatch(t)]


def token_works(tok, cfg):
    """True when `claude auth status` signs in on this token alone (checked before anything is saved)."""
    from run_kit import claude_door
    env = dict(claude_door.base_env(), CLAUDE_CODE_OAUTH_TOKEN=tok)
    if cfg.get("config_dir"):
        env["CLAUDE_CONFIG_DIR"] = os.path.expanduser(cfg["config_dir"])
    try:
        r = subprocess.run([claude_door.binary(), "auth", "status"], capture_output=True, text=True, timeout=30, env=env)
        return bool(json.loads(r.stdout).get("loggedIn"))
    except Exception:
        return False
