---
name: garden
description: Recurring codebase gardening - make the repo more deterministic, verifiable and token-efficient for agents, one small proven PR per session. Pair with /loop or a scheduled task.
---
Every team needs a gardener. Agents copy what exists, so weeds spread fast.

Each session, pick at most one bed and ship one PR:

1. Weeds: dead code, unused exports, legacy APIs with few callers (migrate callers, then delete), duplicate helpers.
2. Comments: run `python3 ${CLAUDE_PLUGIN_ROOT}/harness/comment_ratchet.py check` and /no-comments on the noisiest directory; lower the baseline with `update`.
3. Prose: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prose_inventory.py .`; convert one enforceable rule into a check (/prose-to-code).
4. Repeated corrections: open entries in `.kitchen/corrections.tsv` or repeated review comments; encode one (/make-it-impossible).
5. Ladder: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ladder.py .`; climb one rung if a past bug justifies it (/ladder-audit).
6. Verification drift: re-run the project's verify skill; fix what drifted.

Rules: the PR must be behavior-preserving or prove its behavior change; every new check must fail on a real past violation; report bytes of agent-facing text and comments removed.

Schedule it: `/loop 1d /garden`, or a scheduled task running `claude -p "/garden"` on a fresh checkout.
