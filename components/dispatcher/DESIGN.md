# Dispatcher — design

One job in, run on the first runner with room, one log line out. Stdlib only, Python 3.9.

## Files

| File | What |
|---|---|
| `runners.json` | the runners and, per job kind, the order to try them |
| `dispatch.py` | the command: `run`, `dry`, `status`, `claude-2` |
| `doors.py` | one function per runner kind: `claude`, `codex`, `openrouter` → a `Result` |
| `rest.py` | resting state (`runs/dispatcher/state.json`) and reset-time parsing |
| `test_dispatch.py` | unittest, no real calls (doors are swapped for fakes) |
| `README.md` | plain words: what it does, the four commands |
| `../run-kit/run_kit/codex_door.py` | NEW: one `codex exec` call on this Mac's login, returns text + tokens |
| `../run-kit/run_kit/openrouter_door.py` | NEW: one OpenRouter chat call through Prizm's key loader, returns text + tokens + cost |

No existing run-kit file changes. `tiers.json` is read, never written.

## runners.json

```json
{
  "runners": {
    "claude-1": {"kind": "claude", "config_dir": null, "note": "this Mac's current Claude login"},
    "claude-2": {"kind": "claude", "config_dir": "~/.claude-accounts/claude-2", "note": "second Claude account, signed in once"},
    "codex":    {"kind": "codex",  "model": null, "note": "codex exec on this Mac's login"},
    "cheap":    {"kind": "openrouter", "model": "gpt-6-luna", "untested": true, "note": "an OpenRouter model from models.json"}
  },
  "order": {
    "designs": ["claude-1", "claude-2"],
    "checks":  ["claude-2", "claude-1", "codex"],
    "reads":   ["codex", "claude-2", "cheap"],
    "none":    []
  },
  "rest_default_minutes": 60,
  "auth_rest_minutes": 360
}
```

`config_dir: null` = don't set `CLAUDE_CONFIG_DIR` (the CLI's own default login). `~` expands.
Claude model per job = `run_kit.tiers.shared()[job]` (the one model table; never edited here). A runner
may carry `"models": {"reads": "...", ...}` to override per job; codex `model: null` = codex's own default.

## A job

`dispatch.py run --job reads --prompt "..." [--folder DIR] [--card SLUG] [--force-limit RUNNER ...] [--json]`
`dispatch.py run --card SLUG` reads the card with `card.py show SLUG` (card tool: env `CARD_TOOL`, else the
first `~/*/*/handoffs/card.py`): `job:` from its front matter; prompt = its `## Continue prompt` fenced block
when filled (not starting with `<`), else the whole card text; `--prompt`/`--job` override. Folder defaults to
the current folder. Prompt may also come from stdin (`--prompt -`).

Job `none` → no model: logs one line with result `no-model` and exits 0.

## The loop (`dispatch(job, prompt, folder, card, force_limit=())`)

For each runner name in `order[job]`:
1. Resting (state says `until` > now) → skip, note `resting until HH:MM`.
2. claude runner whose `config_dir` folder lacks a login (see Sign-in) → skip as `not signed in` (no call made).
3. In `force_limit` → treat as a usage limit without calling (log line, result `limit (forced)`); NOT written
   to state (a test must not bench a real account).
4. Call its door. Outcome:
   - `ok` → log, return the text. Stop.
   - `limit` → write rest until the parsed reset (else `rest_default_minutes`), log, next runner.
   - `auth` → write rest `auth_rest_minutes` with why `sign-in`, log, next runner.
   - `failed` → log, STOP and return the failure (a hard failure is the job's fault; the next runner would
     fail the same). Transient errors are already retried inside the door; they never move runners.
If every runner is resting/limited → result `no-runner` with the earliest `until`; exit code 3.
Exit codes: 0 ok, 1 failed, 3 no runner with room.

## Doors — `Result`

`doors.py` returns a dataclass/dict: `outcome` (ok|limit|auth|failed), `text`, `model`, `tokens_in`,
`tokens_out`, `cost_usd` (None when unpriced — a subscription is never $0), `reset_at` (epoch or None), `error`
(≤300 chars, never a key).

- **claude**: reuses `run_kit.model.call(prompt, model, label=..., tries=3, timeout=..., runner=fn)`. `fn` is
  our own runner seam: `claude -p --model M --output-format json --append-system-prompt model.PURE_TEXT
  --effort <claude_flags.effort()>` with env = `claude_door.base_env()` (+ `CLAUDE_CONFIG_DIR` when set), cwd
  = folder, prompt on stdin, `claude_door.binary()`. It parses the JSON: `is_error` → return code 1 with the
  `result` text in stderr; else returns `(0, result_text, "")` and stashes `usage.input_tokens`
  (+cache_read+cache_creation) / `usage.output_tokens` / `total_cost_usd` for the door to pick up (a
  closure dict). `model.call` gives transient retry and raises `UsageLimit` / `StageFailed`. Map:
  `UsageLimit` → limit; `StageFailed` whose text matches auth (`not logged in|log ?in|authenticat|expired|
  401|403|invalid api key|oauth`) → auth; else failed. Cost from the CLI JSON is reported as `cost_usd` but
  flagged `subscription: true` in the log (it is the CLI's list-price estimate, not a bill).
- **codex**: `run_kit.codex_door.run(prompt, model=None, cwd=folder, timeout)`.
- **openrouter**: `run_kit.openrouter_door.run(prompt, model_id, timeout, max_tokens)`.

## run_kit/codex_door.py (new)

`run(prompt, model=None, cwd=None, timeout=1800, tries=3) -> dict(outcome, text, model, tokens_in, tokens_out,
reset_at, error)`. Binary = `claude_door.codex_binary()` (None → outcome failed, error "no codex here").
`codex exec --skip-git-repo-check --ephemeral -s read-only --json -o <tmp>/answer.txt [-m model] [-C cwd] -`,
prompt on stdin, env = `claude_door.base_env()` + `CODEX_HOME=~/.codex`. Parse JSONL stdout for the last
event carrying `usage` (`input_tokens`, `cached_input_tokens`, `output_tokens`, whatever names appear — be
tolerant) and any `error` events. Classify the combined error text: usage limit (`usage limit|rate limit
reached|quota|hit your limit`) → limit, reset parsed by `rest.parse_reset`-equivalent kept local
(`try again in N hours M minutes`, `try again at 3:45 PM`, `resets ...`); auth (`login|logged in|
unauthori|401|403|auth`) → auth; transient (`overloaded|timeout|timed out|502|503|529|connection|
temporarily`) → retry with 10s·attempt sleep up to `tries`; else failed. Empty answer with code 0 → failed.

## run_kit/openrouter_door.py (new)

`run(prompt, model_id, timeout=300, max_tokens=None, tries=3) -> same dict + cost_usd`. Reads
`components/models/models.json` for the entry `model_id` (must be `transport: api` and `key_env:
OPENROUTER_API_KEY`) → `vendor_id`, `default_max_tokens`, `cost`. Key through
`components/keys/loader.py` `key("OPENROUTER_API_KEY", required=False)` (loaded by path like
`claude_door._key`); missing → outcome auth, error "OPENROUTER_API_KEY is not in Prizm's .env". POST
`https://openrouter.ai/api/v1/chat/completions` with urllib, JSON body `{model: vendor_id, messages:[{role:user,
content: prompt}], max_tokens, usage: {include: true}}`. 200 → text = choices[0].message.content; tokens from
`usage.prompt_tokens/completion_tokens`; cost = `usage.cost` if present else computed from the models.json
rates. 401/403 → auth; 402 → limit (out of credit, no reset); 429 → limit with `Retry-After` / reset header if
any else transient retry once then limit; 5xx/timeout → retry; else failed. Never put the key in an error.
`check_key()` → bool helper.

## rest.py

`state.json` = `{runner: {"until": epoch, "why": "limit|sign-in", "said": "<≤160 chars>", "since": epoch}}`.
`load()`, `rest(runner, until, why, said)`, `clear(runner)`, `resting(runner, now) -> until|None` (expired
entries ignored). `parse_reset(text, now) -> epoch|None`: handles `resets 3pm`, `resets 3:30pm`,
`resets 2am (Asia/Bangkok)` (zoneinfo when available, else local), `resets at <ISO>`, `try again in 2 hours 13
minutes` / `in 45 minutes` / `in 30s`, `try again at 3:45 PM`, a bare epoch `|1767225600`. A clock time already
past today means tomorrow. State dir = `<prizm root>/runs/dispatcher/` (env `DISPATCH_RUNS` overrides — the
tests use a temp dir). Writes are atomic (tmp + rename) under a lock file so two dispatches don't clobber.

## The log

`runs/dispatcher/<YYYY-MM>.jsonl`, one line per runner tried:
`{"time": ISO local with offset, "card": slug|null, "job", "runner", "model", "tokens_in", "tokens_out",
"cost_usd", "subscription": bool, "result": "ok|limit|limit (forced)|auth|failed|skipped-resting|
skipped-no-login|no-model|no-runner", "seconds", "prompt_chars", "chars_out", "error"}`. No prompt text, no key.
The usage meter reads this file.

## status

`dispatch.py status [--json]` prints a small table, one row per runner:
`runner | up / resting until 18:00 (limit) / not signed in / no key (cheap) | today: N runs, ok K, tokens, $ |
untested` plus the order per job kind. "Signed in" for claude runners = `CLAUDE_CONFIG_DIR=<dir> claude auth
status` JSON `loggedIn` (null config_dir = the default login); cached in state for 10 minutes. claude-2 whose
email equals claude-1's is flagged `same account as claude-1`.

## dry

`dispatch.py dry [--job K]` — for every job kind (or one), the route it would take right now: each runner in
order with its model and whether it is up/resting/not signed in/no key, and which one would answer. No call.

## claude-2

`dispatch.py claude-2` — checks the second account: folder exists? signed in? which email? Prints one line:
`claude-2: signed in as …` or `claude-2: not signed in — folder ready at …; sign in with: CLAUDE_CONFIG_DIR=…
claude auth login`. `--prepare` creates the folder (mode 700). Never reads or prints a credential.

## Observed shapes (2026-11-30, this Mac)

`claude -p --output-format json` on a limit — exit non-zero, one JSON object:
`{"is_error": true, "api_error_status": 429, "api_error": "usage_limit_reached", "result": "You've hit your
weekly limit · resets Dec 4 at 12am (Asia/Saigon)", "usage": {...}, "total_cost_usd": 0}`.
The claude runner seam must put `f"{api_error} {result}"` in stderr so `model.call` sees both "usage" and
"limit" and raises `UsageLimit`. `parse_reset` must handle `resets Dec 4 at 12am (Asia/Saigon)` (month day
at time, tz) as well as `resets 3pm`. On success the JSON has `result` (text), `usage.input_tokens`,
`cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens`, `total_cost_usd`, `modelUsage`.

`codex exec --json` JSONL on success:
`{"type":"thread.started",...}` `{"type":"turn.started"}` `{"type":"item.completed","item":{"type":
"agent_message","text":"ok"}}` `{"type":"turn.completed","usage":{"input_tokens":24434,"cached_input_tokens":
8320,"cache_write_input_tokens":0,"output_tokens":5,"reasoning_output_tokens":0}}`. Errors arrive as
`{"type":"error","message":...}` or `{"type":"turn.failed","error":{"message":...}}`; stderr may carry more.
tokens_in = input_tokens (already includes cached); tokens_out = output_tokens + reasoning_output_tokens.
