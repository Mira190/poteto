---
name: kitchen
description: Run a verified agent PR line (the "software factory", which poteto calls a Michelin kitchen) - tickets to isolated workers, harness-run gates, a fresh verifier per PR, humans sample. Use when many independent changes should ship in parallel.
---
A kitchen you own as code. It only works once the inner loop is trustworthy, so check that first.

## 0. Is the inner loop ready?
Run `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ladder.py .`. If there are no tests, no linter, no CI, or no way for an agent to run the app (/verify-app), stop and fix that. Automating a loop that produces slop produces more slop.

## 1. Gates
Write `kitchen.json` (`python3 ${CLAUDE_PLUGIN_ROOT}/harness/kitchen.py init`). Gates are the deterministic checks the harness runs itself: type check, lint, tests, e2e, comment ratchet (`${CLAUDE_PLUGIN_ROOT}/harness/comment_ratchet.py check`). The line is only as good as its gates.

## 2. Tickets
One file per ticket in `kitchen/tickets/<id>.md`: title, context, `## Done when` (observable outcomes), `## Evidence` (what proof to attach). Each ticket must be independent and PR-sized. If two tickets touch the same shared state, sequence them; separate before you serialize.

## 3. Cook
Unattended: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/kitchen.py run -j 3`. Per ticket: fresh worktree and branch, worker agent with the worker brief, gates run by the harness, fresh verifier agent that must end with `VERDICT: PASS|PASS+NOTES|FAIL`. Failures feed back to a new worker, up to `max_attempts`, then the ticket is STUCK.

In-session instead: you are the lead and you do not write code. For each ticket spawn one worker with the Agent tool, `isolation: "worktree"`, briefed to read `${CLAUDE_PLUGIN_ROOT}/agents/worker.md`. Run the gates yourself on its branch. Then spawn the verifier agent (`${CLAUDE_PLUGIN_ROOT}/agents/verifier.md`) on the same branch. Review its verdict, not the diff.

## 4. Taste a sample
`kitchen.py sample 3` picks verified branches. Look at evidence (screenshots, videos, logs) first, code second. You cannot taste every dish.

## 5. Close the loop
Every time you correct an agent: `kitchen.py correct "<mistake>"`, then /make-it-impossible, then `kitchen.py encoded <id> "<check>"`. STUCK tickets mean the environment is missing something; fix the environment, not the agent. `kitchen.py stats` shows first-try rate, verdicts, reverts and how many corrections became checks.
