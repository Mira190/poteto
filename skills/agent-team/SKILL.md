---
name: agent-team
description: Design or run a team of agents like a manager (High Output Management) - chief of staff, a lead that does not code, workers with one owner per task, verifiers, explicit outputs and trust levels. Use when splitting work across many agents or bots.
---
Managing agents is managing people with no EQ and no context. Output of the team is what counts; your leverage is the environment and the briefs.

Shape (few good agents beat many):
- chief of staff: takes intent from anywhere (chat, issues, alerts, bug reports), finds the owner, keeps the list of decisions waiting on the human
- lead: breaks a project into independent PR-sized tasks with acceptance criteria; picks model and effort per task; never writes code
- workers: one owner per task, fresh context, own worktree; write a recipe skill they read but cannot edit when the task repeats
- verifier: fresh per change, did not write it, proves by running things, returns PASS / PASS+NOTES / FAIL
- gardener: recurring /garden

Briefs are the product. Each kickoff names the goal (outcome, not steps), done-when, evidence required, fences (what not to touch), and where to write results. Point at files instead of pasting context.

Trust ladder per agent: read-only, then act with approval, then own an outcome. Widen access as its track record grows.

Indicators to watch (HOM): first-try pass rate, verifier FAIL reasons, revert rate, human interrupts per task, corrections not yet encoded. A repeated failure across agents is an environment problem: fix the codebase or the checks (/make-it-impossible), not the prompt.

Multiplayer: keep the whole team (humans and agents) in one shared project or thread where the work happens, so done and next are visible without standups.

For a runnable line with gates and verifiers, use /kitchen.
