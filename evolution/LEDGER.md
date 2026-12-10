# Evolution ledger

Written by `harness/evolve.py report` from `evolution/ledger.jsonl`. Rules: `evolution/config.json`.

| when | kind | what | verdict | why | eval score before -> after | cost |
|---|---|---|---|---|---|---:|
| 2026-12-10 | prune | skill:agent-team | failed-gates | skills/deep-first/SKILL.md: mentions /agent-team, which is not a skill here | 0.96 -> - | $0.00 |
| 2026-12-10 | prune | Retire the agent-team skill | accepted | no eval case dropped beyond the tolerance | 0.91 -> 0.95 | $2.93 |
| 2026-12-10 | lesson | Test the asked-for property, and prove checks fail on the bug and pass on two different correct fixes | rejected | new case lesson-567e2b4aac scored 0.50 with a gain of +0.00 over no plugin | 0.96 -> 0.91 | $6.36 |
| 2026-12-10 | lesson | Prove a fix's check tests the asked-for property on the bug and two different correct fixes | rejected | new case lesson-567e2b4aac scored 0.50 with a gain of +0.00 over no plugin | 0.96 -> 0.89 | $8.65 |
| 2026-12-10 | lesson | Prove a fix's check on the bug and two different correct fixes before trusting it | audit-failed | The eval case can pass without the lesson being learned, so it fails the audit. The four gates (ruff, check_skills, comment_ratchet, unit tests) all pass. | 0.96 -> 0.95 | $8.13 |
| 2026-12-10 | reopen | human:6ceea4aaf2 | reopened | the loop now refuses hollow cases and feeds the auditor's reasoning back | - -> - | $0.00 |
| 2026-12-10 | lesson | Prove a fix's test fails on the bug and passes on two differently built correct fixes before trusting it | audit-failed | The eval's proof grader checks wording, not outcome, so the case can pass without the lesson being learned. | 0.99 -> 0.89 | $14.07 |

7 attempts, 1 accepted, $40.13 spent.

## Retention

Each eval case's score when it joined the suite and in the latest baseline. A drop beyond the regression tolerance means a later change unlearned it.

| case | joined with | score then | score now | |
|---|---|---:|---:|---|
| comment-weeds | seed | 0.93 | 1.00 |  |
| prose-audit | seed | 0.89 | 0.94 |  |
| repeat-mistake | seed | 1.00 | 1.00 |  |
| root-cause-price | seed | 1.00 | 1.00 |  |
| vocab-coyote | seed | 1.00 | 1.00 |  |

## Lesson briefs

| brief | accepted (archived count half) | not accepted |
|---|---:|---:|
| brief.md | 0 | 4 |
