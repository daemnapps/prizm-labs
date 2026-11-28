---
name: brand-launch
description: Launch a brand from zero with one trigger. A hunch goes in (one line, a product or ingredient and a market); the launch checklist runs start to end through the tools in this repo, and one page shows where it stands, including the steps this repo has no tool for yet. Use whenever someone says "launch a brand", "new brand from zero", "I have a hunch about <product>", "run the launch for <brand>", "start a new offer", "take <ingredient> from idea to ads", "where is <brand>'s launch", or "continue the launch".
---

# Brand launch: hunch in, brand out

> **Runs:** the checklist in `brands/_TEMPLATE/launch.json`, step by step, through the tool each step names.
> A brand that already sells uses `brand-activation` instead.

Everything runs from Prizm Labs: Prizm's own keys (its `.env`) and Prizm's own private `runs/`; never the team workspace's keys, runs or tools. Only what is in this repo runs. Every step names its tool. A step marked `gap` has no tool here: do not do it by hand,
do not fill it from general knowledge, do not invent its how-to. Show it on the page as a gap, so the tool gets built
and added to `launch.json`.

## Private by default

Every step of a launch runs with `PRIVATE_BRAND=1` and `DRIVE_ROOT=$(python3 components/run-lanes/lanes.py drive <brand>)`
in its environment: the brand's own Drive folder (set in `~/.prizm/lanes.json`, `brand_drive`) is the only Drive any
tool reaches; no company shared drive is read or written; research is never pushed to a public repository. A brand
with no Drive folder yet gets none (make one first). After each step, `python3 components/run-lanes/lanes.py mirror`
copies the brand's runs into its Drive folder. Output stays in Prizm's private `runs/`, the brand's private repo and its
own Drive folder.

Never run a tool from `lab/`: in this checkout `lab/` is a link into the team workspace, so a tool there runs the team's code, keys and run folder. If a step's tool lives only in `lab/`, it is a gap: bring it into `components/` first.

## 1. Start

- Ask for one line if it wasn't given: the product or ingredient, and the market. That line is the hunch. Nothing else
  of the owner's goes in; research steps read only that line.
- The brand's home is a private offer workspace (`components/offer-workspaces`): its own repo, holding `brands/<brand>/`,
  `offers/` and `runs/`, with Prizm pinned inside it, never the other way round. Creating the repo is the owner's click.
- Copy `launch.json` into the brand's home and keep progress in `launch-progress.json` (`done`, `skipped`).
- "Continue the launch": start at the first step not in `done` or `skipped`.

## 2. Run the steps in order

For each step with status `ready`: run its tool, fill what it fills, mark it `done`, move on without waiting.

- **Research** follows `components/research-fill/process.json` exactly; check where it stands with
  `python3 components/research-fill/fill.py status --brand <brand>`.
- `later`: the step needs something the brand doesn't have yet (own customer words). Skip it and come back.
- `gap`: put it on the page as a gap and keep going with the next ready step.

## 3. Stops

Stop and put the step on the page as the owner's click only where the step says `owner_click`: creating the repo,
the matrix picks, the margin envelope, approval and going live. Also stop before spending past a cap or sending a
message to anyone outside.

## 4. One page

One page per brand: the hunch, what each finished step produced (with its receipts), every step's state, the gaps, and
the owner's clicks on top. Follow the `owner-pages` skill.

## Never

- Never do a gap step by hand or from general knowledge.
- Never fill a research step from what the owner said.
- Never put brand facts in Prizm Labs itself.
