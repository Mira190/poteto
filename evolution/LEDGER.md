# Evolution ledger

Written by `harness/evolve.py report` from `evolution/ledger.jsonl`. Rules: `evolution/config.json`.

| when | kind | what | verdict | why | eval score before -> after | cost |
|---|---|---|---|---|---|---:|
| 2026-12-10 | prune | skill:agent-team | failed-gates | skills/deep-first/SKILL.md: mentions /agent-team, which is not a skill here | 0.96 -> - | $0.00 |
| 2026-12-10 | prune | Retire the agent-team skill | accepted | no eval case dropped beyond the tolerance | 0.91 -> 0.95 | $2.93 |

2 attempts, 1 accepted, $2.93 spent.
