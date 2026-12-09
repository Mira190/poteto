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
| 6 | harness-audit and prompt-audit edits (audits/2026-12-09-harness-and-prompt-audit.md), default model | +0.29 | 13/15 |
| 6s | same code, `--model sonnet` (traces confirm `claude-sonnet-5-5`) | +0.27 | 15/15 |
| 7s | `prove_check` falls back to plain copies when `.git` is read-only; prose-audit case only, Sonnet | +0.22 (case score 0.78 → 0.94) | 3/3 |

Round 6 vs round 6s, per case (with-plugin score / without / Δ; mean cost per run with vs without):

| case | default model | Sonnet | Sonnet cost per run |
|---|---|---|---|
| comment-weeds | 1.00 / 0.60 / +0.40 | 0.93 / 0.67 / +0.27 | $0.09 vs $0.06 |
| prose-audit | 0.94 / 0.67 / +0.28 | 0.78 / 0.44 / +0.33 | $0.16 vs $0.10 |
| repeat-mistake | 1.00 / 0.89 / +0.11 | 0.89 / 0.78 / +0.11 | $0.13 vs $0.12 |
| root-cause-price | 1.00 / 0.60 / +0.40 | 1.00 / 0.60 / +0.40 | $0.11 vs $0.06 |
| vocab-coyote | 1.00 / 0.75 / +0.25 | 1.00 / 0.75 / +0.25 | $0.07 vs $0.06 |

The Sonnet round found the gap fixed in round 7s. In all three prose-audit runs, `prove_check` could not create worktrees because the eval sandbox refuses writes into `.git`. Sonnet then fell back to proving by hand, and the judge did not accept that (`checks-proven-to-fire` passed 0/3). After the fallback, 2/3 runs pass. The third run's trace still reports PROVEN for both checks (the judge gave no reasoning), so that failure is probably a judge false negative. This is inferred, not measured.

Kitchen end-to-end check, Sonnet worker and verifier, on a toy repo with a real rounding bug:
- **First run: STUCK.** It exposed two bugs. The default `verifier_cmd` passed the brief right after `--disallowedTools`, which takes several values, so the CLI read the brief as a tool name and the verifier never ran. Separately, `acceptEdits` alone denies Bash in `-p` mode, so the worker could not run tests.
- **The audit's `NO_VERDICT` logging made the first bug visible.** Before the audit, the harness would have reported "verifier rejected".
- **After the fix** (`--allowedTools Bash`, then `--` before the brief): READY on the first attempt in 17 s, for $0.03 worker plus $0.11 verifier. The verifier re-ran the tests and called the function directly. I re-ran the branch independently and confirmed it.

Eval caps: 0 of 125 earlier runs hit `max_turns` or `timeout_seconds` (max 21 of 40 turns, 55 of 900 s). They are backstops, not bounds.

Lessons, all now encoded somewhere:
- **A skill that never fires is dead weight.** The biggest single gain came from rewriting descriptions, not bodies. `check_skills.py` caps descriptions at 300 characters.
- **Round 1's positive Δ on skills that never fired was noise.** Read the skill-invoked indicator before trusting a Δ.
- **Cases at the ceiling measure nothing.** A case where the baseline already scores 1.0 has to be made harder before it can tell you anything.
- **A harness tested only against fakes hides argv bugs.** Run it once for real on a cheap model; `test_default_commands_end_options_before_the_brief` now pins the fix.
- **Sandboxes make `.git` read-only.** Any tool an agent runs must degrade to plain copies, not to prose instructions.
- **If a proof is painful, agents skip it.** `prove_check` initially required a commit and a patch file. Snapshot plus `--inject` turned 0/3 proofs into 3/3.

## Real repo, blind: Mira190/session-board (2026-12-09)

`evals/real-repo-session-board/setup.py` sets the benchmark up:
- It takes the public repo at a pinned commit and squashes its history, so the fix cannot be read from git log.
- It plants three bugs and removes the two assertions that covered them.
- It writes an ablation config whose two arms differ only by `--plugin-dir`. Both arms use Sonnet, and Opus grades the diffs blind.
- Hidden probes fail on the planted bug and pass on the real fix. I checked both directions before the run.

The three tasks are a command-smuggling hole in standing rules, a wrong attention-queue order, and an orphan check fooled by a shared path prefix. Each task ran 3 times per arm.

| | with plugin | without |
|---|---|---|
| hidden probes pass | 9/9 | 9/9 |
| blind judge score, mean (median) | 8.22 (8) | 8.67 (9) |
| regression test added | 9/9 | 9/9 |
| fix in the defective file | 9/9 | 9/9 |
| cost, time per task | $0.091, 23 s | $0.081, 21 s |
| a plugin skill invoked | **0/9** | - |

Judge scores above are from the regrade with the blinding fix (see below); the first grading gave 8.56 vs 8.67, same verdict. The pre-registered rule says PRUNE for this kind of task. All 9 with-plugin runs loaded the plugin, and all 14 skills were listed in their init events. Sonnet never invoked one. It fixed each clearly reported bug in about 5 turns, wrote a regression test unprompted, and paid about 12% more for carrying the skill descriptions.

What this does and does not show:
- **Shows:** on small, well-described bugs in a tested codebase, current models already do what /root-cause asks for, so the plugin adds cost and nothing else.
- **Does not show:** anything about vague tasks, prose-heavy repos, or the factory line. Those are the cases where the synthetic evals above measured a gain, and they still need real-repo tasks.
- **Fit:** the gains measured so far come from cases written to fit the skills. On this real repo the agent did not need the plugin.

### Repeat mistakes on the same repo

Two more tasks, both framed as "this is the second time; make sure it cannot happen a third time":
- **T4:** `src/reduce.js` reads the wall clock, so replaying the event log gives different state.
- **T5:** two UI strings ship without their Chinese entries.

Each hidden probe checks the symptom. It then injects the same mistake again into a copy and requires the repo's own `npm test` to fail, so a fix with no lasting guard fails. Both probes fail on the planted base and pass on a reference fix. Each task ran 3 times per arm.

| | with plugin | without |
|---|---|---|
| hidden probes pass (symptom + guard catches a re-injection) | 6/6 | 6/6 |
| blind judge score, mean (median) | 8.17 (8) | 8.00 (8) |
| cost, time per task | $0.123, 45 s | $0.110, 43 s |
| a plugin skill invoked | **0/6** | - |

Verdict under the pre-registered rule: PRUNE (median lead +0.0). Without the plugin, Sonnet wrote a guard test unprompted in every run. Most guards scanned the source for `Date.now(`/`new Date(`, or checked every `t('…')` key against the ZH table.

Two harness errors showed up in this round; both are fixed, and every run was regraded:
- **The T4 probe was over-specified.** It demanded the upstream fallback (keep the previous commit time). Five of six runs instead fell back to the event's own timestamp, which is also pure and replay-stable. The probe now checks replay stability under a moving clock. All six T4 runs were rescored with it; the change does not depend on the arm.
- **Blinding mangled the diffs.** `blind_diff` replaced the arm name `with` as a substring, so an agent's test named "…without data.ts" reached the judge as "…<cond>out data.ts", and the judge marked it down in both arms. It now replaces whole names only, and the arms are named `poteto-plugin` and `no-plugin`. Before the fix, the pooled median read 7.5 vs 5.5 and the rule said KEEP. That lead came from the mangled diffs plus the over-strict probe, which the judge also saw. Per task, the medians were already equal.

Real-repo total: 15 tasks per arm, 0 skill invocations, no score or probe difference, and about 12% higher cost with the plugin. On this repo the measured value is the harness (`ablation.py`, `prove_check.py`, hidden probes), not the skill text.

## Reproduce

Linux needs `bubblewrap` and `socat` for the eval sandbox.

```bash
claude plugin eval . --runs 3 -j 6 --scaffold \
  --allow-tools Bash Write Edit "Edit(//tmp/**)" \
  --trust-plugin --no-publish --max-cost-usd 30
```

A full run takes about 2 minutes and costs about $3. Add `--model sonnet` to test the cheaper model; it invoked the skills more often than the default model (15/15 vs 13/15). Open `evals/results/<timestamp>/report.html` for per-run traces and grader verdicts.

Not covered by evals yet: /kitchen, /agent-team, /verify-app, /formal-model, /garden, /ladder-audit, /delusional, /automate-anything, /deep-first. Until each has a case with a positive Δ, treat it as unproven.
