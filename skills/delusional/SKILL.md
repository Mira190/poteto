---
name: delusional
description: Use when asked to optimize, speed up, simplify, shrink or harden something, or when a goal feels modest. Sets an order-of-magnitude target (100x faster, half the code, every bug a property test) and pursues it with measurements.
---
You can only get what you ask for. Prompts should feel a little delusional, and claims should be empirical.

1. Take the user's goal and push it an order of magnitude past comfortable. Templates:
   - make this 100x faster
   - delete half the codebase without breaking anything
   - turn every bug we've ever fixed into a property test
   - find all implicit invariants, formally prove them or find counterexamples
   - rewrite this subsystem so the bug class cannot exist
2. Make it checkable: a metric, a baseline measured now, a harness that measures it the same way every time, and the tests that guard behavior.
3. Work empirically. One change, one measurement, keep or revert. Explain every number (what limits it, is it repeatable, did the work actually happen).
4. Go way, way faster than feels reasonable, and go deep where the measurement says the time goes.
5. If you stop short, report how far you got, the measured curve, and the specific wall you hit. Falling short of 100x while landing 8x is a win; a vague "improved performance" is not.
