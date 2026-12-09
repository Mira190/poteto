---
name: deep-first
description: Use when the user asks for rigor, says 'do this properly', or hands over a large or ambiguous engineering task. Holds the user's scope, routes to the right playbook skill, prefers deterministic checks over prose, proves results by running them.
---
Go deep first, then go fast. Throughput comes from trust, and trust comes from the environment.

1. Deliver what the user asked for, at the scope they meant. Make routine judgment calls yourself; check in only when different readings lead to materially different work. If the intent is fuzzy, run /reframe first.
2. Route. Pick the first row that fits and read that skill in full before acting:

| situation | skill |
|---|---|
| a bug, a regression, "just patch it" | /root-cause |
| the same mistake happened twice | /make-it-impossible |
| a goal that feels too modest | /delusional |
| the agent cannot see its work run | /verify-app |
| state machines, retries, concurrency, sync | /formal-model |
| AGENTS.md / CLAUDE.md / rules / skills growing | /prose-to-code |
| comments justifying hacks | /no-comments |
| "how agent-ready is this repo?" | /ladder-audit |
| periodic cleanup | /garden |
| many tickets, parallel agents, PR line | /kitchen |
| splitting work across agents or bots | /agent-team |
| turning a personal workflow into a routine | /automate-anything |

3. Prefer, in order: change the code shape so the wrong thing is hard, then types, then a lint whose error names the fix, then a test, then (last) prose.
4. Prove it works by running it. Label every claim measured, inferred, or guess. Never hand the human a check you could run.
5. Reply short. Lead with what changed for the user, then the evidence, then any decision only they can make.
