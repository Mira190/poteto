---
name: no-comments
description: Use whenever the user asks to clean up, review, tidy, reduce or remove code comments or docstrings. Classifies each comment, deletes noise, fixes or files the hacks comments excuse, keeps real external quirks, adds a ratchet.
---
Agents use comments as permission. A comment excusing a temporary workaround spreads like a weed.

1. Scope: a directory or the whole repo. Classify every comment; for more files than you can read in a few tool calls, hand the scan to the comment-weeder agent (`${CLAUDE_PLUGIN_ROOT}/agents/comment-weeder.md`) and keep its table:
   - tautology: restates the code: delete
   - stale: refers to code or behavior that no longer exists: delete
   - excuse: justifies a hack: delete, and fix the hack now if small, else file an issue
   - decision record: a non-obvious choice: move to an ADR or the PR/commit message
   - quirk: an external fact the code cannot express (browser bug, vendor API oddity): keep, prefix `KEEP:`
2. For every comment that claims a constraint ("must be called after X", "never null here"), encode the constraint as a type, assertion, name, or test, then delete the comment.
3. Add the ratchet to CI: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/comment_ratchet.py update` once, then `check` as a gate. Better still, turn it into a lint rule in the repo's own linter.
4. Report lines removed, hacks fixed, issues filed.
