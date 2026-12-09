---
name: prose-to-code
description: Use when AGENTS.md, CLAUDE.md, rules, skills or architecture docs are growing, ignored, or need an audit. Converts enforceable rules into tests/lints proven to fire, deletes restated code, and ablation-tests what text remains.
---
Unstructured text in a codebase is a liability until an eval says otherwise.

1. Inventory: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prose_inventory.py . --claims`. Confirm each claim's bucket:
   - restates code or types: delete
   - mechanically enforceable: convert to a type, lint, compiler check, typed API or test, then delete the prose
   - irreducible judgment: candidate to keep, only if short
2. Enforce first. Prove each converted rule fires before you delete its text: `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prove_check.py --check "<test or lint cmd>" --inject '<file>::<violating line>'` (appended at the end of the file; when the violation must sit inside a function, use `--patch <diff>`). Show the PROVEN output. Keep security and ops guardrails until their enforcing code exists. Shrink the always-loaded root file to what no check can catch.
3. Blinded ablation before keeping anything else:
   - `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ablation.py init > ablation.json`
   - pick 1-2 real tasks from this repo's history with an objective rubric; put probe tests outside the repo (`probe_dir`)
   - write the prune rule into the config before any run (default: drop the larger text set unless its median beats the smaller by 2 points with no probe regression)
   - conditions A full, B domain-only, C minimal root; 3 replicates each
   - `ablation.py run`, `ablation.py grade` (judge from a different model family if you can), `ablation.py report`
4. Read the transcript audit: text never opened is dead weight. Delete everything that fails the pre-registered rule.
5. Report the scorecard. Turn recurring failure modes into tests or lints, not new prose.
