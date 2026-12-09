---
name: reframe
description: Use when the user describes a feel, behavior or quality they want without precise terms (game feel, UX, performance, concurrency) or asks for help wording a prompt or spec. Finds expert vocabulary and rewrites the request with testable criteria.
---
You can only prompt what you can imagine, and you can only imagine what you have words for.

1. Restate what the user wants in plain words. Ask nothing you can infer.
2. Collect 5-12 precise terms that name the thing, from the home field and neighboring fields. Examples of the kind of word to look for:
   - games: coyote time, hitstop, impact frame
   - UX: perceived latency, optimistic UI, progressive disclosure, information scent, graceful degradation
   - systems: liveness, deadlock freedom, linearizability, idempotency, backpressure
   - logic: vacuously true, invariant, refinement
3. For each term: one-line definition, and one line on how it applies here.
4. Rewrite the user's request using the terms that fit, with concrete acceptance criteria the terms imply.
5. Return the rewritten prompt only. Do not start the work unless asked.
