#!/usr/bin/env python3
"""Dispatcher: one job in, run on the first runner with room, one log line out.

    python3 dispatch.py run --job reads --prompt "..." [--folder DIR] [--card SLUG] [--force-limit RUNNER] [--json]
    python3 dispatch.py dry [--job KIND]
    python3 dispatch.py status [--json]
    python3 dispatch.py claude-2 [--prepare]
    python3 dispatch.py token claude-1|claude-2 [--again]   (long-life token into Prizm's .env, never shown)

Exit codes: 0 ok, 1 failed, 3 no runner with room. Stdlib only, Python 3.9."""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "run-kit"))
sys.path.insert(0, str(HERE))

import doors  # noqa: E402
import rest  # noqa: E402

SIGNIN_TTL = 600


def config():
    return json.loads((HERE / "runners.json").read_text())


# ------------------------------------------------------------------ sign-in

def login_info(name, cfg, fresh=False):
    """{"ok", "email", "expires", "token"} for a claude runner. Only a signed-in answer is kept (10 minutes): a
    signed-out one is asked again every time, so a sign-in shows the moment it lands."""
    now = time.time()
    cache = rest.load().get("_signin") or {}
    c = cache.get(name)
    if c and c.get("ok") and "token" in c and not fresh and now - c.get("at", 0) < SIGNIN_TTL:
        return c
    info = dict(doors.claude_login(cfg), at=now)
    cache = dict(cache)
    if info["ok"]:
        cache[name] = info
    else:
        cache.pop(name, None)
    rest.update("_signin", cache)
    return info


def signed_in(name, cfg, fresh=False):
    """(ok, email) for a claude runner."""
    i = login_info(name, cfg, fresh)
    return bool(i.get("ok")), i.get("email")


def signin_note(name, cfg):
    """'long-life token' or 'sign-in ends Dec 1 17:07' for a claude runner; '' otherwise."""
    if cfg.get("kind") != "claude":
        return ""
    i = login_info(name, cfg)
    if i.get("token"):
        return "long-life token"
    exp = i.get("expires")
    if not exp:
        return ""
    try:
        t = datetime.fromisoformat(exp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return ""
    return "sign-in ends %s" % _hhmm(t)


def _hhmm(epoch):
    """18:00 today; 'Dec 4 00:00' on another day."""
    t = datetime.fromtimestamp(epoch)
    if t.date() == datetime.now().date():
        return t.strftime("%H:%M")
    return "%s %d %s" % (t.strftime("%b"), t.day, t.strftime("%H:%M"))


def runner_state(name, cfg, now=None):
    """('up'|'resting'|'no-login'|'no-key', text)"""
    now = time.time() if now is None else now
    until = rest.resting(name, now)
    if until:
        e = rest.entry(name) or {}
        return "resting", "resting until %s (%s)" % (_hhmm(until), e.get("why", "limit"))
    if cfg["kind"] == "claude" and not signed_in(name, cfg)[0]:
        return "no-login", "not signed in"
    if cfg["kind"] == "openrouter" and not doors.openrouter_has_key():
        return "no-key", "no key (%s)" % name
    return "up", "up"


# ---------------------------------------------------------------------- log

def log(line):
    d = rest.runs_dir()
    p = d / (datetime.now().strftime("%Y-%m") + ".jsonl")
    with open(str(p), "a") as f:
        f.write(json.dumps(line) + "\n")


def _line(card, job, runner, result, prompt_chars, seconds=0.0, r=None, subscription=False, error=None):
    r = r or {}
    return {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "card": card, "job": job,
            "runner": runner, "model": r.get("model"), "tokens_in": r.get("tokens_in"),
            "tokens_out": r.get("tokens_out"), "cost_usd": r.get("cost_usd"), "subscription": subscription,
            "result": result, "seconds": round(seconds, 1), "prompt_chars": prompt_chars,
            "chars_out": len(r.get("text") or ""), "error": (error or r.get("error") or None)}


# ----------------------------------------------------------------- the loop

def dispatch(job, prompt, folder=None, card=None, force_limit=()):
    cfg = config()
    pc = len(prompt or "")
    tried = []
    if job == "none" or not cfg["order"].get(job):
        if job != "none" and job not in cfg["order"]:
            log(_line(card, job, None, "failed", pc, error="unknown job kind"))
            return {"result": "failed", "runner": None, "text": "", "tried": tried, "error": "unknown job kind: %s" % job}
        log(_line(card, job, None, "no-model", pc))
        return {"result": "no-model", "runner": None, "text": "", "tried": tried}
    for name in cfg["order"][job]:
        rc = cfg["runners"][name]
        sub = rc["kind"] in ("claude", "codex")
        now = time.time()
        until = rest.resting(name, now)
        if until:
            e = rest.entry(name) or {}
            log(_line(card, job, name, "skipped-resting", pc, subscription=sub,
                      error="resting until %s (%s)" % (_hhmm(until), e.get("why", "limit"))))
            tried.append({"runner": name, "result": "skipped-resting"})
            continue
        if rc["kind"] == "claude" and not signed_in(name, rc)[0]:
            log(_line(card, job, name, "skipped-no-login", pc, subscription=sub))
            tried.append({"runner": name, "result": "skipped-no-login"})
            continue
        if name in force_limit:
            log(_line(card, job, name, "limit (forced)", pc, subscription=sub))
            tried.append({"runner": name, "result": "limit (forced)"})
            continue
        t0 = time.time()
        r = doors.call(rc, job, prompt, folder)
        secs = time.time() - t0
        out = r.get("outcome")
        log(_line(card, job, name, out, pc, secs, r, sub))
        tried.append({"runner": name, "result": out})
        if out == "ok":
            return {"result": "ok", "runner": name, "model": r.get("model"), "text": r.get("text") or "", "tried": tried}
        if out == "limit":
            until = r.get("reset_at") or (time.time() + cfg["rest_default_minutes"] * 60)
            rest.rest(name, until, "limit", r.get("error") or "")
        elif out == "auth":
            rest.rest(name, time.time() + cfg["auth_rest_minutes"] * 60, "sign-in", r.get("error") or "")
        else:
            return {"result": "failed", "runner": name, "text": "", "tried": tried, "error": r.get("error")}
    untils = [u for u in (rest.resting(n) for n in cfg["order"][job]) if u]
    earliest = min(untils) if untils else None
    log(_line(card, job, None, "no-runner", pc, error=("earliest %s" % _hhmm(earliest)) if earliest else None))
    return {"result": "no-runner", "runner": None, "text": "", "tried": tried, "until": earliest}


# --------------------------------------------------------------------- card

def _card_tool():
    t = os.environ.get("CARD_TOOL")
    if t:
        return t
    found = sorted(glob.glob(os.path.expanduser("~/*/*/handoffs/card.py")))
    return found[0] if found else None


def read_card(slug):
    tool = _card_tool()
    if not tool:
        raise SystemExit("no card tool found")
    text = subprocess.run([sys.executable, tool, "show", slug], capture_output=True, text=True).stdout
    job = None
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if m:
        jm = re.search(r"^job:\s*(\S+)", m.group(1), re.M)
        job = jm.group(1) if jm else None
    prompt = text
    cp = re.search(r"## Continue prompt\s*\n+```[^\n]*\n(.*?)```", text, re.S)
    if cp and cp.group(1).strip() and not cp.group(1).strip().startswith("<"):
        prompt = cp.group(1).strip()
    return job, prompt


# ----------------------------------------------------------------- commands

def cmd_run(a):
    job, prompt = a.job, a.prompt
    if a.card:
        cj, cp = read_card(a.card)
        job = job or cj
        prompt = prompt or cp
    if prompt == "-":
        prompt = sys.stdin.read()
    if not job:
        sys.exit("need --job (or a card with job:)")
    res = dispatch(job, prompt or "", a.folder or os.getcwd(), a.card, tuple(a.force_limit or ()))
    code = {"ok": 0, "no-model": 0, "no-runner": 3}.get(res["result"], 1)
    if a.json:
        print(json.dumps(res))
    else:
        if res["result"] == "ok":
            print(res["text"])
        sys.stderr.write("dispatch: %s%s\n" % (res["result"], " on " + res["runner"] if res.get("runner") else ""))
    return code


def _model_for(name, cfg, job):
    if cfg["kind"] == "claude":
        return doors.claude_model(cfg, job)
    return (cfg.get("models") or {}).get(job) or cfg.get("model") or "(default)"


def cmd_dry(a):
    c = config()
    jobs = [a.job] if a.job else list(c["order"])
    for job in jobs:
        order = c["order"].get(job, [])
        if not order:
            print("%-8s no model" % job)
            continue
        winner = None
        print(job)
        for n in order:
            st, txt = runner_state(n, c["runners"][n])
            if st == "up" and not winner:
                winner = n
            u = " (untested)" if c["runners"][n].get("untested") else ""
            print("   %-9s %-28s %s%s" % (n, _model_for(n, c["runners"][n], job), txt, u))
        print("   -> would answer: %s" % (winner or "nobody (no runner with room)"))
    return 0


def today_counts():
    p = rest.runs_dir() / (datetime.now().strftime("%Y-%m") + ".jsonl")
    today = datetime.now().strftime("%Y-%m-%d")
    out = {}
    try:
        lines = p.read_text().splitlines()
    except OSError:
        return out
    for ln in lines:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        r = d.get("runner")
        if not r or not str(d.get("time", "")).startswith(today) or str(d.get("result", "")).startswith("skipped") \
                or d.get("result") == "limit (forced)":
            continue
        o = out.setdefault(r, {"runs": 0, "ok": 0, "tokens": 0, "usd": 0.0})
        o["runs"] += 1
        o["ok"] += 1 if d.get("result") == "ok" else 0
        o["tokens"] += (d.get("tokens_in") or 0) + (d.get("tokens_out") or 0)
        o["usd"] += d.get("cost_usd") or 0
    return out


def cmd_status(a):
    c = config()
    counts = today_counts()
    rows = []
    e1 = signed_in("claude-1", c["runners"]["claude-1"])[1] if "claude-1" in c["runners"] else None
    for n, rc in c["runners"].items():
        st, txt = runner_state(n, rc)
        if rc["kind"] == "claude" and st == "up" and n != "claude-1":
            em = signed_in(n, rc)[1]
            if em and em == e1:
                txt += " (same account as claude-1)"
        k = counts.get(n, {"runs": 0, "ok": 0, "tokens": 0, "usd": 0.0})
        note = signin_note(n, rc) if st != "no-login" else ""
        rows.append({"runner": n, "state": txt, "signin": note, "today": k, "untested": bool(rc.get("untested"))})
    if a.json:
        print(json.dumps({"runners": rows, "order": c["order"]}))
        return 0
    for r in rows:
        k = r["today"]
        print("%-9s | %-34s | %-26s | today: %d runs, ok %d, %d tokens, $%.2f%s" % (
            r["runner"], r["state"], r["signin"], k["runs"], k["ok"], k["tokens"], k["usd"],
            " | untested" if r["untested"] else ""))
    for j, o in c["order"].items():
        print("%-8s %s" % (j, " > ".join(o) if o else "no model"))
    return 0


def cmd_claude2(a):
    rc = config()["runners"]["claude-2"]
    d = Path(os.path.expanduser(rc["config_dir"]))
    if a.prepare and not d.is_dir():
        d.mkdir(parents=True, mode=0o700)
        os.chmod(str(d), 0o700)
    if not d.is_dir():
        print("claude-2: not signed in - folder missing at %s; run with --prepare to create it" % d)
        return 0
    ok, email = signed_in("claude-2", rc, fresh=True)
    if ok:
        print("claude-2: signed in as %s" % (email or "(email not shown)"))
    else:
        print("claude-2: not signed in - folder ready at %s; sign in with: CLAUDE_CONFIG_DIR=%s claude auth login" % (d, d))
    return 0


def save_key(name, value, env_file=None):
    """Write NAME=value into Prizm's .env (replace the line, or add it), owner-only. The value is never printed."""
    p = Path(env_file) if env_file else HERE.parents[1] / ".env"
    lines = p.read_text().splitlines() if p.is_file() else []
    out, done = [], False
    for ln in lines:
        if re.match(r"\s*(export\s+)?%s\s*=" % re.escape(name), ln):
            if not done:
                out.append("%s=%s" % (name, value))
                done = True
            continue
        out.append(ln)
    if not done:
        out.append("%s=%s" % (name, value))
    p.write_text("\n".join(out) + "\n")
    os.chmod(str(p), 0o600)


def cmd_token(a):
    """Make a runner's long-life token: `claude setup-token` under its own config folder, in this terminal.
    The screen is recorded to a private temp file only long enough to lift the token into Prizm's .env."""
    import shutil
    import tempfile
    rc = config()["runners"].get(a.runner) or {}
    if rc.get("kind") != "claude" or not rc.get("token_key"):
        print("%s has no long-life token slot" % a.runner)
        return 1
    if doors.long_life_token(rc) and not a.again:
        print("%s: long-life token already in Prizm's .env (--again to replace it)" % a.runner)
        return 0
    env = {**os.environ, **{k: v for k, v in doors.claude_env(rc).items() if k == "CLAUDE_CONFIG_DIR"}}
    env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    fd, rec = tempfile.mkstemp(prefix="setup-token-")
    os.close(fd)
    os.chmod(rec, 0o600)
    try:
        subprocess.run(["script", "-q", rec, shutil.which("claude") or "claude", "setup-token"], env=env)
        tok = next((t for t in doors.token_candidates(Path(rec).read_text(errors="replace"))
                    if doors.token_works(t, rc)), None)
    finally:
        try:
            with open(rec, "r+") as f:
                f.write("\0" * os.path.getsize(rec))
        except OSError:
            pass
        os.remove(rec)
    if not tok:
        print("%s: no working token came back; nothing saved" % a.runner)
        return 1
    save_key(rc["token_key"], tok)
    login_info(a.runner, rc, fresh=True)
    print("%s: long-life token checked and saved to Prizm's .env as %s" % (a.runner, rc["token_key"]))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="dispatch")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--job")
    r.add_argument("--prompt")
    r.add_argument("--folder")
    r.add_argument("--card")
    r.add_argument("--force-limit", action="append")
    r.add_argument("--json", action="store_true")
    d = sub.add_parser("dry")
    d.add_argument("--job")
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    c2 = sub.add_parser("claude-2")
    c2.add_argument("--prepare", action="store_true")
    t = sub.add_parser("token")
    t.add_argument("runner")
    t.add_argument("--again", action="store_true")
    a = p.parse_args(argv)
    return {"run": cmd_run, "dry": cmd_dry, "status": cmd_status, "claude-2": cmd_claude2, "token": cmd_token}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
