---
name: component-create
description: The front door for anything new that would become a component — reuse first, then build, then join the system with one row that records its lane, which kind of model each step needs, and whether it stays. Use when someone says "new component", "create a component", "make this a component", "add a tool to the system", "we need a tool that…", "/component-create <job>". It runs the system skills in order and writes the row; it builds nothing that already exists.
---

# component-create — reuse first, then one new row

> **Front door only:** activates no component. It runs `/system-research`, `/system-fit` and
> `/system-ready`, then `components/system/system.py`. Their rules live in their own files.

## The steps

**1. Research.** Run `/system-research` on the job. Search this repo even where that skill's sources are
absent: `python3 components/system/system.py map`, `components/system/components.json`, `TOOLS.md`,
`.claude/skills/`, then the code under `components/`.

**2. Use it → stop.** If the whole job answers **use it**, name the entry point and how to run it. Nothing
is built and no row is written. **Extend it** goes on, in the existing folder. **Someone is building it** →
stop and say who.

**3. Fit.** Run `/system-fit <folder>` on the planned work. Reuse what it names.

**4. Build** in one folder, `components/<name>/`, one job, brand-agnostic.

**5. Ready.** Run `/system-ready <folder>` and clear what it marks.

**6. Join.** `python3 components/system/system.py place <folder>` prints the row. Fill it into
`components/system/components.json` (an extended component already has a row: update that one).

| Field | Write |
|---|---|
| `lane` | the one session lane that owns it; the list is `lanes` in `system.json` |
| `jobs` | each step in `steps` → `none` (no model) · `reads` (the answer is in the input) · `checks` (applies written rules) · `designs` (makes calls nobody wrote down). Never a model id: `components/run-kit/run_kit/tiers.json` picks the model |
| `keep` | `new` for anything just built · `keep` in use · `park` set aside |

**7. Check.** `python3 components/system/system.py check`. It must say OK, or at least print no line about
this folder or its row; report any other line as it stands.

## Never

1. Build before step 1 answers, or after it answers **use it**.
2. Add a second row for a folder, or a second component for a job one already does.
