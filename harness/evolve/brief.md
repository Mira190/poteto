You are improving the poteto-distilled Claude Code plugin in this checkout. A lesson came back {count} times from real use:

{evidence}

{history}Teach the plugin this lesson so an agent using it does the right thing without being told again.

1. Read `distill/principles.md` and the skills the lesson touches. Find what an agent would have needed to know or run to get it right the first time.
2. Choose the highest rung of the determinism ladder that works. An executable check or a harness tool beats a sentence in a skill. A sentence in an existing skill beats a new skill. Prove any new check fires with `python3 harness/prove_check.py`.
3. Add an eval case at `evals/{slug}/case.yaml` (copy the shape of `evals/repeat-mistake/`). Grade outcomes in files or the trace, not wording. The loop refuses a case unless at least one grader fails both on the untouched scaffold and after the graded files are emptied, and it counts only non-`tool_used` graders toward the gain, so checking that a command ran or a file exists proves nothing. Run it with `{eval_cmd} --case {slug} --runs 2` and iterate until it fails without the plugin and passes with it: the loop rejects a case whose with-plugin score does not beat the without-plugin score by 0.1.
4. Keep agent-facing prose flat or shrinking: cut any sentence your change makes redundant.
5. Run `{gates}` until it passes, then commit with a one-line subject that states the lesson. Put no names, quotes or private details from the evidence in files or the commit message.

This attempt is stopped after {minutes} minutes, and anything uncommitted is lost.
