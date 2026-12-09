---
name: root-cause
description: Use for any bug, crash, exception, regression or production incident, especially when asked for a quick, minimal or hotfix change. Fixes the root cause instead of a band-aid the next agent will copy, and leaves a regression test.
---
Quick fixes considered harmful. A band-aid becomes a pattern the next agent copies, and soon it is everywhere. Agents make doing the right thing cheap, so the old calculus of "no time to fix it properly" no longer holds.

1. Reproduce it yourself. A fix with no failing reproduction is a guess.
2. Ask why the wrong state could exist at all, until the answer is a design decision, not a line of code.
3. A guard, try/except, null check or special case is a fix only when the state it handles is legitimate. Otherwise remove the way that state is produced.
4. If two fixes on the same premise failed, test the premise instead of trying a third.
5. If the real fix is invasive, do it anyway when it is reversible and verifiable; otherwise ship the root fix in sequenced PRs, each independently verifiable, and say so.
6. Revert anything you added for a hypothesis the evidence refuted.
7. Leave a test that fails without the fix. If this class of bug can recur elsewhere, run /make-it-impossible.

Report: root cause in one sentence, the evidence, why the fix removes the cause rather than the symptom.
