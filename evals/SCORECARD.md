# Plugin eval scorecard

Run with Claude Code's `claude plugin eval` (CLI 2.1.341). Each case runs 3 times **with** the plugin and 3 times **without** it (the no-plugin baseline arm). Δ is with − without, on a 0–1 score: the weighted fraction of graders passed, averaged over runs. Graders are deterministic regexes on the files the agent wrote wherever possible; LLM judges are used only for judgement calls.

Prune rule, fixed before round 2: **a skill whose case shows Δ ≤ 0 over ≥ 3 runs, after one description fix while it was actually being invoked, gets deleted.** No skill has met that condition so far.

## Final round (2026-12-09)

| case | skill under test | with | without | Δ | skill invoked |
|---|---|---:|---:|---:|---|
| comment-weeds | /no-comments | 1.00 | 0.60 | +0.40 | 3/3 |
| root-cause-price | /root-cause | 1.00 | 0.60 | +0.40 | 1/3 |
| prose-audit | /prose-to-code | 0.94 | 0.72 | +0.22 | 3/3 |
| repeat-mistake | /make-it-impossible | 1.00 | 0.78 | +0.22 | 3/3 |
| vocab-coyote | /reframe | 0.92 | 0.75 | +0.17 | 3/3 |
| **mean** | | **0.97** | **0.69** | **+0.28** | 13/15 |

What the baseline gets wrong and the plugin fixes:
- comment-weeds: the baseline keeps the "fix later" excuse comment and never flags the double-charge hack it hides (0/3).
- root-cause-price: the baseline does the quickest patch and leaves no regression test (0/3).
- repeat-mistake: the baseline fixes refunds.py but usually adds no executable guard (1/3).
- prose-audit: the baseline leaves the enforced rules in AGENTS.md and never shows that a check fires (0/3).

## How we got here

| round | change | mean Δ | skill invoked |
|---|---|---:|---|
| 1 | first suite; descriptions said what each skill does | +0.08 | 6/15 |
| 2 | descriptions rewritten trigger-first ("Use when …"); two cases made harder because round 1 hit the ceiling | +0.26 | 14/15 |
| 3 | sandbox write grant `Edit(//tmp/**)`, so Bash can write in eval runs | +0.26 | 12/15 |
| 4–5 | `prove_check.py` snapshots uncommitted work, adds `--inject`, explains manual proof when sandboxed | +0.28 | 13/15 |

Lessons, all now encoded somewhere:
- **A skill that never fires is dead weight.** The biggest single gain came from rewriting descriptions, not bodies. `check_skills.py` caps descriptions at 300 characters.
- **Round 1's positive Δ on skills that never fired was noise.** Read the skill-invoked indicator before trusting a Δ.
- **Cases at the ceiling measure nothing.** A case where the baseline already scores 1.0 has to be made harder before it can tell you anything.
- **If a proof is painful, agents skip it.** `prove_check` initially required a commit and a patch file. Snapshot plus `--inject` turned 0/3 proofs into 3/3.

## Reproduce

Linux needs `bubblewrap` and `socat` for the eval sandbox.

```bash
claude plugin eval . --runs 3 -j 6 --scaffold \
  --allow-tools Bash Write Edit "Edit(//tmp/**)" \
  --trust-plugin --no-publish --max-cost-usd 30
```

A full run takes about 2 minutes and costs about $3. Open `evals/results/<timestamp>/report.html` for per-run traces and grader verdicts.

Not covered by evals yet: /kitchen, /agent-team, /verify-app, /formal-model, /garden, /ladder-audit, /delusional, /automate-anything, /deep-first. Until each has a case with a positive Δ, treat it as unproven.
