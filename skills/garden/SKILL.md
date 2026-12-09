---
name: garden
description: Use for routine codebase cleanup, tech-debt or maintenance sessions, or scheduled upkeep. Ships one small proven PR that makes the repo more deterministic and token-efficient for agents: dead code, comments, prose, repeated mistakes.
---
Every team needs a gardener. Agents copy what exists, so weeds spread fast.

Each session, pick at most one bed and ship one PR:

1. Weeds: dead code, unused exports, legacy APIs with few callers (migrate callers, then delete), duplicate helpers.
2. Comments: run `python3 ${CLAUDE_PLUGIN_ROOT}/harness/comment_ratchet.py check` and /no-comments on the noisiest directory; lower the baseline with `update`.
3. Prose: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prose_inventory.py .`; convert one enforceable rule into a check (/prose-to-code).
4. Repeated corrections: open entries in `.kitchen/corrections.tsv` or repeated review comments; encode one (/make-it-impossible).
5. Ladder: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ladder.py .`; climb one rung if a past bug justifies it (/ladder-audit).
6. Verification drift: re-run the project's verify skill; fix what drifted.

Every new check must pass `${CLAUDE_PLUGIN_ROOT}/harness/prove_check.py`. Report `python3 ${CLAUDE_PLUGIN_ROOT}/harness/delta.py <trunk>` in the PR body.

Schedule it: `/loop 1d /garden`, or a scheduled task running `claude -p "/garden"` on a fresh checkout.
