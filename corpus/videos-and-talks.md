# Lauren Tan (@poteto): videos and long-form content, plus agent-team structure

Researched 2026-12-09. Scope changed partway through: the coordinator already has the posts from 2026-11-09 to 12-09, so this file covers the content of videos and long-form pieces.

How to read the labels:
- **PRIMARY**: I read the original artifact myself.
- **SECONDARY**: taken from a summary or transcript site.
- **UNCERTAIN**: the sources conflict or can't be checked.

No X page and no YouTube video could be fetched. X returned 402, and the public mirror was denied by the permission system, so I didn't use it. Every quote below therefore comes from a third-party transcript or summary. Wording from YouTube auto-captions may contain transcription errors.

---

## 1. AI Engineer CODE talk: "All Code Is Slop (Except Mine)" (YouTube O_zcc6Xl12g)

- **Video:** https://www.youtube.com/watch?v=O_zcc6Xl12g. The livestream copy is https://www.youtube.com/watch?v=ZZ19zhYnDKY&t=3662s.
- **Talk page:** https://ai.engineer/code/2026/talks/lauren-tan. She is listed as "Principal Engineer, SpaceXSI", on the main stage.
- **Date:** the ai.engineer page gives 2026-11-11. The edited video was posted 2026-11-14 (poteto.fyi, TeamDay).
- **Title:** TeamDay titles its write-up "Lauren Tan: 11,000 Agent PRs a Month, 0.5% Reverted". That is TeamDay's headline, not the talk's title.
- **Secondary sources:** poteto.fyi/en/interviews (timestamped quotes); TeamDay (https://www.teamday.ai/ai/lauren-tan-spacexsi-grok-bot-11000-agent-prs-lint-rules); youtubesummary.com/summary/O_zcc6Xl12g (an AI summary with no quotes); aliirz.com/the-factory-comes-after-the-loop (2026-11-20); sf.themuhammadali.com case study (updated 2026-11-23).

**Abstract (ai.engineer page, quoted as the page gives it):**
- "When an agent makes the same mistake again, it is tempting to add another warning to AGENTS.md."
- "Lauren Tan wants the correction to land somewhere harder to ignore: the codebase, an API, or an executable check."

### Reconstructed structure

This order is my best reconstruction from the summaries.

1. **Opening and trust framing.** She says she shipped about 3,000 PRs to production last month by herself, many of them while she slept. Getting there took about six months.
   - Quote (aliirz): "Some people like to call this a software factory. But I like to keep it simple and I think of it as all about trust."
2. **The codebase is the prompt.** Agents copy existing patterns, including workarounds and tech debt.
   - Quote (poteto.fyi, 05:26): "one such lesson is that anything that requires nuance to use well often leads to slop"
   - She bans nuanced patterns outright and enforces the bans with lint rules and dependency checks.
3. **Corrections become deterministic checks.**
   - Quote (poteto.fyi, 03:08; TeamDay): "So whenever you're correcting your agent, think about how you can make that a deterministic check instead of adding…"
   - Quote (aliirz): "every time we correct our agents, it turns into one of these deterministic checks."
4. **The inverse pyramid of effort.** The order runs from most effort to least: codebase work (API design, architecture, refactoring), then static analysis, then verification, then prose rules and AGENTS.md, which form the thinnest layer (TeamDay).
5. **The Dune framework and lint constraints.** These details come from youtubesummary:
   - `useEffect` is banned in product code except in framework internals.
   - Electron renderer and main code live in separate directories, and imports across that boundary are banned.
   - Lint error messages point to the root cause.
6. **Comments ban.**
   - Quote (poteto.fyi, 08:20): "we decided to just ban 99% of comments"
   - Her reason is that agents use comments to justify shortcuts.
7. **Review evidence, not diffs.**
   - Reviewers look at videos, screenshots and diagrams. Agents run the app through the Chrome DevTools Protocol (CDP), and a "feature map" gives everyone a shared vocabulary for features (youtubesummary).
   - She says most of her token usage now goes to verification (TeamDay; poteto.fyi has no timestamp for this).
8. **Formal methods.**
   - TLA+ models core flows, including cross-device notifications.
   - Lean proves properties of a virtualization library, aimed at no flicker or jitter.
   - Bombadil does property-based UI testing.
   - pstack's /statechart skill renders user-facing state machines.
   - Quote (TeamDay): formal methods are "certainly not a silver bullet."
9. **Results.**
   - Quote (poteto.fyi, 13:39): "last month, our team shipped a ridiculous 11,000 pull requests to production, which is a wild number"
   - About 0.5% of PRs were reverted, and the team cuts a stable client release about once a day.
   - About 227 people made at least one PR in October.
   - Her own review load went from about 3 PRs a day in 2024 to nearly 300 now.
   - Quote (TeamDay): "most product code that we land no longer really requires deep human review."
   - aliirz notes that she gives no baseline for the revert rate.
10. **Automated bug fixing.** After each release, a Cursor Project fuzzes the build the way a user would, opens a fix PR for each bug it finds, and auto-merges it.
11. **Closing: the loop comes before the factory.**
    - Quote (poteto.fyi, 15:40; TeamDay; aliirz): "if your inner coding loop produces slop, then automating that loop just produces more slop."
    - Her recommendations, in order: fix the codebase first, add lint and architecture constraints, clean up tech debt, invest in verification, and only then automate the wider workflow.
- The sf.themuhammadali case study rates her autonomy at "Level 4 of 5". That rating is the case study's own framing.

---

## 2. September 2026 talk: "How I shipped 2,000 PRs last month: trusting AI agents"

- **Talk:** Lauren Tan for the Grok Bot Galaxy livestream.
- **X post:** https://x.com/poteto/status/2102050467505430555, dated 2026-09-21 according to redreamality.
- **Video:** https://www.youtube.com/watch?v=NjoZoUm85x0 (textpurr gives 2026-09-22 and a length of 38:02).
- **Secondary transcript:** https://textpurr.com/transcript/how-i-shipped-2000-prs-last-month-trusting-ai-agentsgrok-botlauren-tan

**UNCERTAIN: the PR figure.** The transcript says 2,000 PRs. The coordinator's title says 2,500, and the 2,500 figure actually comes from the Matt Pocock stream (section 2b). The postgrok "2026-10-05 software factory" source is the Matt Pocock stream (MN9dGgmLyso), not this talk.

### Structure (textpurr timestamps)

1. **00:00 Intro.** She shipped about 2,000 PRs, and she says that was never a goal. She prefers "Michelin kitchen" to "software factory" and crosses out "software factory" on her slide.
2. **02:02 Origin.** At Cursor she did manual performance work on the agents window using Chrome DevTools traces and heap snapshots. That work led her to verification skills.
3. **05:11 The trust problem.** People babysitting 1 to 5 agents can't scale to about 100 agents without trust, or they get slop PRs and regressions.
4. **06:50 Levels of verification.** At the low end, agents run and debug the app. At the high end is formal verification (Lean, TLA+), which she says is still open.
5. **08:37 ControlGlass and the feature map.** A CLI drives the app through CDP, and a feature map works like a sitemap plus "materialized memory". Together they let agents interpret vague bug reports.
6. **12:33 Correctness vs quality.** Verification shows that code is correct. pstack skills are what bring it up to the team's quality standard.
7. **14:56 Agent-friendly architecture.** Her layers, strongest to weakest: the codebase as memory, static analysis, rules/BugBot/skills, and a human-only style guide.
8. **18:56 The Dune framework.** The easy path is the correct path. Comments are banned, import boundaries are enforced, and anti-patterns are made hard to copy. She proposes a "gardener" role on every team.
9. **32:18 Outer loop and mission control.** Grok Bot connects to Slack, Datadog and Sentry, and kicks off cloud agents through routines.
10. **35:15 Closing.** Trust is what lets you parallelize. Her order for fixing agent mistakes is codebase first, then static analysis, then rules and skills.

### Quotes (textpurr transcript, SECONDARY)

- "So, last month I did something pretty crazy: I shipped 2,000 pull requests to production."
- "A lot of how I'm able to do this is through trust."
- "I like the analogy of a Michelin kitchen better"
- "I am the bottleneck, and I need to be able to take all of the knowledge that I have as an engineer"
- redreamality renders the same line slightly differently: "I'm the bottleneck, and I need to move what engineers know into this set of agents so that not everything gets stuck on me."
- "you can really trust your agents more, parallelize your work"
- "It essentially is a form of materialized memory: how exactly does your application work?"
- "use things like the Chrome DevTools Protocol or whatever other protocol that you have for debugging"
- "agents love taking shortcuts"
- "agents were just using the comments around the code as justification"
- "every team really needs a role that I'm calling a gardener"
- "Grok Bot is really great at providing what I call the outer loop"
- "you trust the environment so much that your agents can just be free"

## 2b. Matt Pocock livestream, 2026-10-02/03 (YouTube MN9dGgmLyso)

This is the postgrok "software factory" source: https://postgrok.com/sources/2026-10-05-youtube-poteto-software-factory. Quotes are from auto-captions (SECONDARY).

- "The 2,500 PRs are not 2,500 features." (46:01)
- "the single most important skill that should be in your toolkit is verification." (16:24)
- "Michelin Kitchen is the thing I've landed on." (11:20)
- "for scale, you cannot be tasting every single dish that comes out of your kitchen" (49:34)
- "I almost feel like the new job of the engineer is really to spend time on the environment." (26:17)
- "Cursor projects are my inner loop and Grok bot is my outer loop." (42:13)
- "I was the meat proxy between my agent and Chrome DevTools." (05:11)
- "make the easy thing the right thing" (06:09)
- "context not control" (41:40)

Ideas in the stream:
- An autopilot spawns verifier agents for each PR. You can tune the number from 10 down to 1.
- She samples PRs rather than reviewing every one.
- When many agents repeat the same mistake, she fixes the environment, not the agent.
- She admits one-way-door changes such as data loss are still hard to verify.
- She mines transcripts for repeated corrections and turns them into skills.

---

## 3. X article "Automate Anything with Grok Bot" (2026-11-18)

- **Links:** https://x.com/poteto/status/2123159537016533493 (article id per the coordinator: x.com/i/article/2122921713864171520).
- **Sources:** the mirror at https://youmind.com/landing/x-viral-articles/grok-bot-automation-guide (attributed to @poteto) and poteto.fyi/en/articles. Both SECONDARY.
- Subtitle: "No Code Guide".

### Structure

1. **Automation is a way of thinking.** A goal plus a process; her examples are baking an apple pie and changing a flat tire.
   - Quote: "Automation is really just a way of thinking that anyone can learn."
2. **Grok Bot is for everyone.** You describe the task in plain English, and the bot writes code and uses a computer.
3. **Start with the goal, the end state, not the steps.** Don't mistake a step (filling in a form) for the goal. Example goals: saving money, scheduling bookings, gathering product feedback.
4. **The process.** Brain-dump your steps, tools, checks and information sources. Have the bot restate the goal and process, and confirm them before it acts.
5. **Teach your bot how you think.** Explain your decisions, edge cases and how to verify the work. Her example: a booking isn't done until it is saved and the customer is confirmed.
6. **Let bots improve themselves.** Give them feedback sources such as reviews and email. Log timestamps to find delays. Use consistent IDs across tools so data can be joined.
   - Quote: "the more computerized your business is, the better for bots and automation."
7. **Make bots work automatically with routines,** triggered by a schedule or an event.
   - Quote: "Without a routine, bots will only do the work when you ask them to."
8. **Install Dr Eggbot,** her bot designer.

---

## 4. YC podcast: "From Software Factories to Everything Factories"

- **Listing:** "The Rise of AI Coworkers", YC Lightcone, 2026-11-14. YouTube: https://www.youtube.com/watch?v=y1-9yeYLJUo. Podcast listing: https://podscan.fm/e/ep_g9m8rab4lnq4xz2q.
- **People:** hosts Garry Tan, Jared Friedman and Craig Cannon; guests Lauren Tan and Roman Ugarte.
- **Sources (SECONDARY):** podscan, poteto.fyi/en/interviews (its transcript is missing roughly 33:16 to 49:18), TeamDay (https://www.teamday.ai/ai/roman-ugarte-lauren-tan-grok-bot-ai-coworkers-trust-ladder).

### Content

- **What Grok Bot is.** A product for "AI teammates" with names, identities, skills and tools. It went from internal prototype to launch in about seven weeks.
- **Design principles.** Work is organized around bots, not chats or files. Each bot gets its own computer and tools. Bots are always on and proactive.
- **Trust ladder.** Bots move from read-only, to taking actions, to owning a job or outcome. You onboard them like employees and widen access as trust grows.
- **Multiplayer problem.** Bots don't know whom to listen to in a thread with several people.
- **Single-thread build.** She built a whole feature in one Slack thread.
- **What stays human.** Small fixes are automated. User-facing changes get dogfooded first.
- **Broader theme.** As building gets cheap, the hard part becomes deciding what to build and why.

### Quotes

From poteto.fyi, timestamped:
- "Grokbot is meant to be this product where you can create AI teammates. And we mean that seriously." (01:09)
- "It's as if you were to onboard an employee who has no EQ and no social awareness of the room." (14:46)
- "I didn't even look at Cursor for this project. We did it all in this Slack thread. It's got 200 messages" (25:09)
- "Lauren is putting up 4,000 PRs a month" (52:20; a co-host or Ugarte says this, not Lauren)

From podscan (speaker inferred from context):
- "I sort of see myself as the explorer"
- "I like to call it my outer loop."
- "I can talk to them like a real co-worker, you know, in the Slack chat, a thread"

From TeamDay:
- "I've gotten to a point where I essentially have my agents merge their own pull requests."
- "the default is if something doesn't get internal product market fit, we don't ship it."

## 4b. Other videos in the window

**Grok Bot Q&A with Matt Palmer, 2026-11-20** (https://www.youtube.com/watch?v=doLKqG8TefU). Quotes from poteto.fyi (SECONDARY):
- "You should get 7% more usage out of your plan and up to 15% more on routine runs." (13:30)
- "you've basically moved that out of the context window into its own truth" (18:40; on putting stable behavior into a skill kept in git)
- "I think an anti-pattern is just, like, slop in, slop out." (34:10)
- "for me, writing is like a form of thinking" (34:21)

**Latent Space, "Why AI Agents Are Turning Into Bots" / "Deep Dive on Grok Bot 1.0", 2026-12-04.**
- Video: https://www.youtube.com/watch?v=wyM8cSv85hk. Podcast: https://latent.space/p/deep_dive_on_grok_bot_1_0_lauren_tan_matt_palmer_spacexsi/
- Guests: Lauren Tan and Matt Palmer. Digg says it was recorded at AI Engineer CODE.
- Quotes from poteto.fyi (SECONDARY):
  - "we shipped 11,000 pull requests last month. That does not mean we have 11,000 new features." (15:30)
  - "the bottleneck has really become intent" (17:39)
  - "you have spent a hundred billion tokens this week. What did you ship?" (55:15)
- Quotes from Digg: "models do not understand identity very well at the moment" and, on bot-to-bot collaboration, "Could be better".
- StartupHub, via a search snippet only (page returned 403, UNCERTAIN):
  - She runs 10 to 15 autonomous bots that talk to each other and file PRs.
  - She puts the practical cap at about 100 skills.
  - Grok Bot had 400K weekly users in September; Palmer says 800K paid weekly users in October.

---

## 5. Agent-team structure (chief of staff, managers, workers)

These are the best-supported pieces:

- **Peter Yang / Behind the Craft, "We Built Grok Bot. Here Are Our 14 Best Bots"** (2026-09-27, https://youtu.be/xZ5TEaleUdg; creatoreconomy.so and youtubesummary, SECONDARY).
  - A **chief-of-staff bot** routes tasks to the right bot, chains actions together, and passes engineering work to a **technical-lead bot**.
  - Her lead bot is named **Matcha**. Matcha "does not write code itself". It breaks projects into pieces for **eng bots**, and each eng bot spins up **Cursor cloud agents** to do the work.
  - The tech lead picks different models and reasoning levels for different tasks.
  - **Dr. Eggbot** designs and audits the other bots: it reviews setups and transcripts, recommends new bots and skills, and flags expensive routines.
  - Other bots: designer (Figma through MCP), writer, personal assistant, social media, podcast. In group chats, PM, designer and engineer bots each answer from their own role.
  - Quoted phrase from her: "really massive agent swarms".
- **SozAI transcript of the Matt Pocock stream** (SECONDARY):
  - "I have the equivalent of like more than 10 chiefs of staff, right? Each working on a different area."
  - "I have one that's working on performance of the Grockbot desktop app."
  - "it can see the forest right uh in addition to actually doing the execution."
  - The coordinators, called "chief of staff" or "executive chef", delegate to sub-agents. (Caveat: the SozAI page is titled "30+ agents", but the transcript never gives that number.)
- **Outer and inner loop** (aiidelist, 2026-09-05; based on her Maven workshop on 2026-08-12 and the MTS interview at https://www.youtube.com/watch?v=A63sedG-p5Q):
  - Grok Bots collect bugs from Slack, X complaints and feature ideas.
  - A **Chief of Staff** finds the feature owner and forwards the report.
  - An engineering bot drives a Cursor Cloud Agent, giving it the repo, the problem, acceptance criteria and the evidence required.
  - She receives PRs with screenshots and videos attached.
  - In pstack's Full Autopilot, each PR has one owner, and fresh verifier workers check it before the root coordinator decides whether to merge.
- **Named bots** (poteto.fyi posts, SECONDARY):
  - **sandcastle**: release manager; DMs contributors, kicks off builds, runs a fuzz swarm.
  - **poteto**: engineer bot; gets issues from sandcastle and starts a Cursor Project to fix them.
  - **Dr Eggbot**: bot designer.
  - **tibot**: read-only mention monitor.
  - **samwise**: codebase gardener (2026-12-05).
- **Her own advice (2026-10-31 post):** "you don't need a lot of bots. a few good bots can be more useful and easier to manage than a large team."
- **Official xAI framing** (x.ai/news/introducing-grok-bot and the PM guide, via search snippets): people run several bots with one managing the others. A chief of staff sits on top with a specialist for each lane, and an engineering-manager agent breaks work down, delegates to IC eng agents, and checks the output against the goal.
- **UNVERIFIED: "20+ agents: chief of staff, 3 managers, 16 workers".** The coordinator attributed this to digg.com/ai/c1gotxm7. When I fetched that page, it was a Matt Van Horn post about her (x.com/mvanhorn/status/2111481583668797694), and the fetch showed no such org chart. aiidelist also flags "20+ GrokBots" as unconfirmed.

---

## Core ideas, with supporting quotes (all SECONDARY)

- **Trust comes before parallelism.**
  - "A lot of how I'm able to do this is through trust."
  - "you can really trust your agents more, parallelize your work"
  - "Some people like to call this a software factory. But I like to keep it simple and I think of it as all about trust."
- **Turn corrections into deterministic checks.**
  - "So whenever you're correcting your agent, think about how you can make that a deterministic check"
- **The inverse pyramid.**
  - "this forms an inverse pyramid: you want most of your effort at the top, least at the bottom." (X, 2026-10-16)
- **Verification is the core skill.**
  - "the single most important skill that should be in your toolkit is verification"
  - She says most of her tokens go to verification.
  - "i now consider adversarial reviews mostly a waste of tokens." (X, 2026-11-03)
- **A feature map plus CDP lets agents drive the app.**
  - "It essentially is a form of materialized memory"
  - "use things like the Chrome DevTools Protocol"
- **The codebase is memory and the prompt; ban comments.**
  - "we decided to just ban 99% of comments"
  - "agents were just using the comments around the code as justification"
- **Prune AGENTS.md and prose.** In the 2026-12-03 prompt, step 1 inventories the text, step 2 moves enforceable rules into lint, types or tests, and step 3 runs a blinded A/B/C ablation.
  - "Audit all unstructured agent-facing text in this repo (AGENTS.md, skills, cursor rules, architecture/spec markdown docs)"
- **Prompts should be "a little delusional"** (2026-11-28). The example is "delete half the codebase without breaking anything".
- **Vocabulary is capability.**
  - "learn new words. you can only ask for what you can imagine" (2026-12-02)
- **PR factory numbers, by source:**
  - 1,000 PRs a month (earlier talk)
  - 2,000 (September talk)
  - 2,500 (Pocock stream)
  - 3,000 (AIE CODE)
  - "4,000" (YC, said by a co-host or Ugarte)
  - 11,000 for the team, with about 0.5% reverted
- **Michelin kitchen vs software factory.**
  - "I like the analogy of a Michelin kitchen better"
  - "you cannot be tasting every single dish"
  - "centralized software factories are planned economies" (2026-12-06)
  - "engineers don't want a centralized factory, CTOs do" (2026-12-06)
- **The inner loop comes before the outer loop.**
  - "if your inner coding loop produces slop, then automating that loop just produces more slop."
- **Gardening.**
  - "every team really needs a role that I'm calling a gardener"
  - The samwise bot (2026-12-05).
