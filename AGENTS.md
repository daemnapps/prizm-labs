# AGENTS.md

For any coding agent that opens this repo: Codex (ChatGPT's agent), Claude Code, or another.
The instructions are the same ones Claude Code reads. Follow them exactly.

**Card first, every session** (Codex and any other agent), on a machine that has the card tool, before other work:

The card tool is `~/devel/daemn/handoffs/card.py`, written `<card.py>` below. <!-- agnostic: ok -->

- `python3 <card.py> tree` (rules: `playbooks/session-standard.md` beside the card tool)
- Already carded: `python3 <card.py> claim <slug>`
- New: `python3 <card.py> new YYYY-MM-DD-<lane>-<task> --title "LANE · Task" --side prizm-labs --summary "<one sentence>" (--parent <main slug> | --role main|solo) --model <model you run on> --job <none|reads|checks|designs>`
- Then: `python3 <card.py> update <slug> --set "runner=codex · <account>" --set "model=<model you run on>"` (another tool: its own name in `runner`)
- Session title = card title, where the tool allows it.
- Finished: `python3 <card.py> close <slug> --outcome "<one line>"`
- A subagent briefed by another session is covered by that session's card.

1. Read [`.claude/CLAUDE.md`](.claude/CLAUDE.md) first: how to help the person (they are probably not technical: run
   things yourself, talk in plain words, never ask them to run a command or paste a key into chat), the hard rules
   on keys and brand data, and what "activate Prizm Lab" does.
2. Then [`CLAUDE.md`](CLAUDE.md) (the repo rules) and [`TOOLS.md`](TOOLS.md) (every tool, by job).
3. For marketing work, [`components/WORKFLOWS.md`](components/WORKFLOWS.md) is the routing index: which workflow
   makes which output, and which skill and component to use.
4. Skills: every skill is a folder with a `SKILL.md`, in `.agents/skills/` (the same folder as `.claude/skills/`).
   When the person's words match a skill's description, read that `SKILL.md` and follow it.
5. Keys come from the person's own `.env` (see `.env.example`) through `components/keys/loader.py`. Never print one.
6. Brand folders live in `brands/<brand>/`, or are linked there from the brand's own repo. They never go into this
   public repo.

A question or a read-only review does not authorize spending, generating, sending or going live.
