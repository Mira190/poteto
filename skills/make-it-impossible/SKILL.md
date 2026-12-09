---
name: make-it-impossible
description: Use when the same mistake keeps coming back (in git history, review comments or agent corrections). Encodes it as architecture, types, a lint naming the fix, or a test, and proves the check catches the real past mistake.
---
When you correct an agent, the correction belongs in the codebase, not in a longer AGENTS.md.

1. Find repeats. Read `git log` (fix:, revert, hotfix), review comments, past agent transcripts and `.kitchen/corrections.tsv`. Keep only mistake classes seen at least twice.
2. For each class, encode it at the highest level that works:
   1. architecture: remove the API or path that allows the mistake; migrate callers, then delete the legacy API
   2. types: make the illegal state unrepresentable
   3. lint: a custom rule whose error message names the fix ("use `db.tx()`; raw `pool.query` skips the audit log")
   4. test: a behavior test, a property test, or a model that replays the past bug
   5. prose, last, and only for judgment no tool can decide
3. Prove each check: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prove_check.py --check "<cmd>" --fix <sha> --paths <src> --expect "<the fix it names>"`. Not PROVEN means not done.
4. Use a ratchet when existing violations are too many for one PR: baseline count, may only go down.
5. One verifiable PR per mistake class. Keep a table in the PR body: mistake, enforcer, proof it fires.
