---
name: formal-model
description: Use when bugs come from state machines, retries, concurrency, sync, distributed protocols or parsers, or when asked to prove an invariant. Models it (TLA+, Lean, Z3 or executable model), replays a real past bug, wires it into CI.
---
Tests check examples; models check every reachable state. Use them where real bugs came from concurrency, retries, sync, or state machines. Not a silver bullet.

1. Pick the target by cost: the subsystem with the most expensive past bugs and the weakest tests. Name one past bug to replay.
2. Extract the state machine from the code: states, events, guards, transitions, what runs concurrently. Draw it as a Mermaid stateDiagram so a human can check it against intent.
3. Choose the tool:
   - TLA+/TLC (or Apalache): distributed or concurrent protocols, retries, notifications across devices
   - Lean: algorithms with properties to prove (layout, virtualization math, parsers)
   - Z3 / design by contract: arithmetic and constraint invariants
   - executable model + property-based test: when the team will not maintain a spec language
4. Write safety properties (nothing bad: no double charge, no lost message) and liveness properties (something good eventually happens).
5. Prove the model is honest: encode the pre-fix behavior and confirm the checker finds the past bug with a short trace; then the fixed behavior passes.
6. Add a CI job that re-runs the checker, plus a drift check that fails when the code's states or events change without the model.
7. Report each counterexample as a minimal step-by-step trace a human can read.
