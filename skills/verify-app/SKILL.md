---
name: verify-app
description: Generate a project-local verification skill so agents can launch, drive and observe the real app (CLI, server, browser via CDP/Playwright, desktop) and attach evidence, plus a feature map. Run it once end to end before handing over.
---
Verification is the most important skill in the toolkit. An agent that cannot see its work run will ship slop.

Interview the repo, not the user. Ask only what the code cannot tell you (credentials, external accounts).

1. Make the checkout healthy: install, build, run the existing tests. Fix what is broken first.
2. Write `.claude/skills/verify-<app>/SKILL.md` with these sections:
   - Launch: one command from a clean, empty data dir to a usable app; how to tell it is ready; teardown
   - Doctor: a read-only check that says whether the app is worth driving right now
   - Drive: how to act like a user (Playwright or CDP for web/Electron, the CLI with real args, HTTP calls); stable selectors and handles
   - Evidence: what to capture (screenshots, video, logs, HTTP traces, DB rows) and where to save it; mocks only at production boundaries
   - Cleanup: stop only what you started; evidence survives
   - Helpers: small executable scripts in the skill dir, each with its invocation shown
3. Seed a feature map, `.claude/skills/verify-<app>/features/`: 3-5 core features, one file each with How to reach it, What good looks like, Known edges, How to verify. It is shared vocabulary for vague bug reports.
4. Execute the generated skill end to end once, on a real feature, and fix it until it works. A verification skill that was never executed is a draft.
5. Re-run it after big changes; correct drift in at most one PR, only with proof.
