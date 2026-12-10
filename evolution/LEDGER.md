# Evolution ledger

Written by `harness/evolve.py report` from `evolution/ledger.jsonl`. Rules: `evolution/config.json`.

| when | kind | what | verdict | why | eval score before -> after | cost |
|---|---|---|---|---|---|---:|
| 2026-12-10 | prune | skill:agent-team | failed-gates | skills/deep-first/SKILL.md: mentions /agent-team, which is not a skill here | 0.96 -> - | $0.00 |
| 2026-12-10 | prune | Retire the agent-team skill | accepted | no eval case dropped beyond the tolerance | 0.91 -> 0.95 | $2.93 |
| 2026-12-10 | lesson | Test the asked-for property, and prove checks fail on the bug and pass on two different correct fixes | rejected | new case lesson-567e2b4aac scored 0.50 with a gain of +0.00 over no plugin | 0.96 -> 0.91 | $6.36 |
| 2026-12-10 | lesson | Prove a fix's check tests the asked-for property on the bug and two different correct fixes | rejected | new case lesson-567e2b4aac scored 0.50 with a gain of +0.00 over no plugin | 0.96 -> 0.89 | $8.65 |

4 attempts, 1 accepted, $17.94 spent.

## Lesson briefs

| brief | accepted (archived count half) | not accepted |
|---|---:|---:|
| brief.md | 0 | 2 |
