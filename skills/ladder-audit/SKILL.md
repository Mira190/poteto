---
name: ladder-audit
description: Use when asked how agent-ready, robust or well-tested a repo is, or where to invest in tooling. Scores the repo on 7 rungs (shape, static analysis, tests, formal, runtime, feedback loop, prose) and ships one PR climbing the lowest rung.
---
The best factory is the one you build yourself from your own code. Most of it is ordinary engineering that pushes agent judgment into determinism.

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/harness/ladder.py .` for file evidence per rung.
2. Read the repo's git log for the last 100 fixes and reverts. Each recurring class of bug points to the rung that would have caught it.
3. Pick the lowest missing rung with a real past bug behind it. Order of leverage:
   1. codebase shape: strict types, illegal states unrepresentable, deep modules, AST codemods, delete dead code and legacy APIs
   2. static analysis: custom lint rules, import boundaries, dead export detection
   3. testing: integration and e2e over unit, golden tests, property tests, mutation testing
   4. formal methods: TLA+, Lean, Z3 for the subsystems that keep breaking (/formal-model)
   5. runtime: invariants, deterministic simulation, record and replay, tracing, flags
   6. feedback loop: CI gates, hermetic builds, sandboxes, fast loops, evals
   7. agent judgment: rules and skills only for what nothing above can decide (/prose-to-code)
4. Implement that rung in one PR. Prove it with `python3 ${CLAUDE_PLUGIN_ROOT}/harness/prove_check.py` against the real past bug.
5. Report: the rung, the past bug it would have caught, and the next rung to climb.
