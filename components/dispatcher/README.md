# Dispatcher

You hand it a job. It runs the job on the first account or model that has room, and writes one line to a log.

## The order

Each kind of job has its own order (kept in `runners.json`):

- designs: Claude 1, then Claude 2
- checks: Claude 2, then Claude 1, then Codex
- reads: Codex, then Claude 2, then the cheap model
- none: no model is used, it just logs that

If an account hits its limit, it is put to rest until the time the limit lifts, and the next one in the order answers. If an account is signed out, it rests six hours. If a job itself fails, it stops there, because the next account would fail the same way.

The cheap model is untested. Do not rely on it yet.

## The commands

- `python3 dispatch.py run --job reads --prompt "..."` runs a job (or `--card NAME` to take it from a card).
- `python3 dispatch.py dry` shows which account would answer each kind of job right now. Nothing is called.
- `python3 dispatch.py status` shows each account: up, resting, or signed out, and what it did today.
- `python3 dispatch.py claude-2` checks the second Claude account (add `--prepare` to make its folder).
- `python3 dispatch.py token claude-1` (or `claude-2`) makes a long-life sign-in for that account and keeps it in Prizm's `.env`, so overnight runs don't stop when the browser sign-in ends. The token is checked before it is kept and is never shown.

`status` also shows when each account's browser sign-in ends, or "long-life token" once one is kept.

To test a limit without using a real account, add `--force-limit claude-2` to a run. Nothing is saved.

## Where the log is

`runs/dispatcher/` in the Prizm folder, one file per month (`2026-11.jsonl`), one line per account tried. It holds numbers and results, never the prompt text. Resting state sits beside it in `state.json`.

Exit codes: 0 done, 1 the job failed, 3 every account is resting.
