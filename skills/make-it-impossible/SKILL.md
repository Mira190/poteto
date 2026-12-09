---
name: make-it-impossible
description: Turn repeated agent or human mistakes into checks that make them impossible. Mines git log, past fixes and review comments; encodes each at the highest level (architecture > types > lint naming the fix > test); proves each check catches a real past mistake.
---
When you correct an agent, the correction belongs in the codebase, not in a longer AGENTS.md.

1. Find repeats. Read `git log` (fix:, revert, hotfix), review comments, past agent transcripts and `.kitchen/corrections.tsv`. Keep only mistake classes seen at least twice.
2. For each class, encode it at the highest level that works:
   1. architecture: remove the API or path that allows the mistake; migrate callers, then delete the legacy API
   2. types: make the illegal state unrepresentable
   3. lint: a custom rule whose error message names the fix ("use `db.tx()`; raw `pool.query` skips the audit log")
   4. test: a behavior test, a property test, or a model that replays the past bug
   5. prose, last, and only for judgment no tool can decide
3. Prove each check: check out the commit before the original fix (or reintroduce the bug), confirm the check fails with a message that tells an agent what to do, then confirm it passes on HEAD.
4. Use a ratchet when existing violations are too many for one PR: baseline count, may only go down.
5. One verifiable PR per mistake class. Keep a table in the PR body: mistake, enforcer, proof it fires.
