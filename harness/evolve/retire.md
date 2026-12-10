Retire the `{skill}` skill from the poteto-distilled plugin in this checkout. The evals will decide whether the plugin is better off without it.

1. Delete `skills/{skill}/`.
2. Remove every reference to it: the README table row, routes to it in other skills and agents, and mentions in `distill/`. Change nothing else; where a sentence only existed to point at `{skill}`, delete the sentence instead of rewording around it.
3. Run `{gates}` until it passes, then commit with the subject "Retire the {skill} skill".

This attempt is stopped after {minutes} minutes, and anything uncommitted is lost.
