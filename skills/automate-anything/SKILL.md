---
name: automate-anything
description: Use when the user wants a recurring personal or business workflow done automatically (reports, inbox, bookings, monitoring). Captures the end state and process, saves it as a skill, adds verification and a schedule or event trigger.
---
Automation is a way of thinking anyone can learn: a goal plus a process.

1. Goal first. Write the end state, not the steps ("every booking saved and the customer confirmed", not "fill in the form").
2. Brain-dump. Ask the user to talk for 10 minutes (voice dictation is fine) as if onboarding a new hire: steps, tools and apps, where information comes from, edge cases, how they decide, how they check it is done.
3. Restate it back in your own words, as goal, inputs, steps, decisions, done-when. Get a yes before acting.
4. Connect the tools the monologue mentions (MCP connectors, CLIs, APIs). Use consistent IDs across tools so data can be joined; log timestamps so delays are visible.
5. Save it as a skill in the repo or `~/.claude/skills/<workflow>/SKILL.md` so it runs the same way every time, with a verification step at the end that checks the end state, not the steps.
6. Make it run without being asked: event-based if the trigger is an event (a reply, a payment, a message), otherwise a schedule (`/loop` or a scheduled task). Event-based beats polling.
7. Give it feedback sources (reviews, replies, errors) and have it propose edits to its own skill when outcomes miss.
