---
name: kitchen
description: Use when many independent changes or tickets should ship in parallel with agents (a 'software factory' or PR pipeline). Runs isolated workers, harness-run gates and a fresh verifier per PR; humans sample.
---
A kitchen you own as code. It only works once the inner loop is trustworthy, so check that first.

## 0. Is the inner loop ready?
Run `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ladder.py .`. If there are no tests, no linter, no CI, or no way for an agent to run the app (/verify-app), stop and fix that. Automating a loop that produces slop produces more slop.

## 1. Gates
Write `kitchen.json` (`python3 ${CLAUDE_PLUGIN_ROOT}/harness/kitchen.py init`). Gates are the deterministic checks the harness runs itself: type check, lint, tests, e2e, comment ratchet (`${CLAUDE_PLUGIN_ROOT}/harness/comment_ratchet.py check`). The line is only as good as its gates.

## 2. Tickets
One file per ticket in `kitchen/tickets/<id>.md`; `kitchen.py lint` enforces the shape. Each ticket must be independent and PR-sized. If two tickets touch the same shared state, sequence them; separate before you serialize.

## 3. Cook
Unattended: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/kitchen.py run -j 3`. A STUCK ticket means the environment is missing a check or a way to run the app.

In-session instead: you are the lead. Hand a ticket to a worker when it is sizeable and independent of the others; a ticket you can finish in a handful of tool calls, do yourself and still send it through the gates and the verifier. Run at most 3 workers at once (the same as `kitchen.py run -j 3`). For each delegated ticket spawn one worker with the Agent tool, `isolation: "worktree"`, briefed to read `${CLAUDE_PLUGIN_ROOT}/agents/worker.md`. Run the gates yourself on its branch. Then spawn the verifier agent (`${CLAUDE_PLUGIN_ROOT}/agents/verifier.md`) on the same branch. Review its verdict, not the diff.

## 4. Taste a sample
`kitchen.py sample 3` picks verified branches. Look at evidence (screenshots, videos, logs) first, code second. You cannot taste every dish.

## 5. Close the loop
Every correction: `kitchen.py correct "<mistake>"`, /make-it-impossible, `kitchen.py encoded <id> "<check>"`. Fix the environment, not the agent. Watch `kitchen.py stats`.
