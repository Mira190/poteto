# pstack research (as of 2026-12-09)

Sources read: shallow clone of `cursor/plugins` (sparse `pstack/`, head 1d1b72a, 2026-12-09) and `backnotprop/pstack` mirror (clones in a local clone). poteto.fyi/en/ fetched. Both x.com posts returned HTTP 402 (not readable); web search did not find "Pt. 1". Summaries below are paraphrased; short quotes are marked.

## 0. Identity, version, license
- Name: pstack, author Lauren Tan (poteto). Tagline: "if you want to go fast, go deep first. pstack helps you write less, but higher quality code. rigorous agent workflows you can parallelize with confidence."
- Version **0.15.51** (`.cursor-plugin/plugin.json` and `plugin.json`). Mirror SYNC-LOG: 0.15.51 synced 2026-12-03 at upstream `aa9d1df` (added `/no-prose`); unchanged through 2026-12-09.
- **License: MIT**, "Copyright (c) 2026 Lauren Tan".
- Layout: `skills/` (60 SKILL.md dirs), `agents/` (poteto-agent, comment-sicko), `docs/guide/01..10`, `docs/harness/claude-code.md` (Cursor->Claude Code name map), `automations/benny/` (dormant Cursor-automations pack: Slack triage + reproduce/fix; not registered as skills).
- Format: Agent Skills (`name`, `description` frontmatter). **Every skill except `setup-pstack` has `disable-model-invocation: true`**: user-invoked only; poteto-mode reaches other skills by reading their SKILL.md by path ("Bundled skills live at `../<name>/SKILL.md`").
- Claude Code install: `/plugin marketplace add cursor/plugins` then `/plugin install pstack@cursor-plugins`; commands become `/pstack:<name>`. A generated harness tree (`harness/pstack/` at repo root) is built by `scripts/generate-pstack-harness-trees.mjs`; CI fails if stale. Mirror installs via `npx skills add backnotprop/pstack`.
- Depends on (not bundled): `/deslop`, `control-ui`, `control-cli` from `cursor-team-kit`; Cursor's `create-skill`, `/loop`, Custom Modes.
- poteto.fyi lists "The Complete Guide to pstack Pt. 2" (X article, 2026-09-09): after verification is solved, decide what to build; use /teach, /recall, /how, /why to build mental models, then prototype and /architect in code rather than documents. (Pt. 1 by inference covers verification/setup; not retrievable.) Talk "All Code Is Slop (Except Mine)" (AI Engineer, 2026-11-14): most effort into deterministic constraints (architecture, lints, types, tests), prose rules/skills as a small last layer. 2026-12-03 post: audit agent-facing text, move enforceable rules to code, ablation-test the rest (= /no-prose).

## 1. Skills / commands (purpose -> principle encoded)

### Entry / meta
| skill | purpose | principle |
|---|---|---|
| poteto-mode | Front door: restate goal, route to one of 22 playbooks, run other skills as steps need them; inline principle index; autonomy + subagent + reply rules | all; "go deep first" |
| poteto-help | Answers pstack questions, hands back a prompt to send, does not start work (tokens cost) | never waste a run |
| setup-pstack | Detect models, pick budget (large/medium/small = xhigh/high/medium), write always-applied per-role model rule (`~/.cursor/rules/pstack-models.mdc`; CC: `~/.claude/rules/pstack-models.md`); idempotent overwrite | encode config in structure |
| automate-me | Mine transcripts, draft your own `<name>-mode` skill on top of pstack | make it yours |
| reflect | Mine transcript for durable learnings; route each to an edit of an existing skill; present Accepted/Rejected/Backlog; wait for approval; edit copies, never plugin cache | encode lessons |
| correct | Find repeated agent-mistake classes (>=2 occurrences); fix at highest level: architecture > types > lint naming the fix > test > docs last; prove each check fails on a real past mistake; keep rule->enforcer table | encode lessons in structure |
| no-prose | Inventory AGENTS.md/CLAUDE.md/rules/skills; classify each claim (restates code / enforceable / judgment); convert enforceable to checks and delete prose; blinded ablation of survivors | encode lessons; subtract |
| figure-it-out | Design an auditable playbook when none fits: frame (falsifiable done, scope, rigor), design phases (harness+baseline first, riskiest first), hypothesis loop, TSV trail, verify | scientific method |
| show-me-your-work | TSV decision log (what, why, evidence, result), `scripts/log.sh` | auditable autonomy |

### Understand / communicate
| skill | purpose |
|---|---|
| how | Subsystem walkthrough, runtime flow, where code should live |
| why | Rationale from the record (commits, PR discussion), cited, inferences marked |
| teach | Runs how+why, one plain explanation built diagram by diagram |
| recall | Rebuild recent working context from own transcripts + shared record |
| in-your-own-words | Restate the user's goal/problem before work |
| sharpen | Make a prompt deeper not bigger (what a top pro would do, raw material, methods, outside check); rewrite prompt only |
| reframe | Teach expert vocabulary + neighboring-field terms, then rewrite the description |
| ketchup / ketchup-video | Catch the user up since last message; list every decision waiting on them |
| bro | Restate last message in plain language |
| unslop | Cut AI tells from writing |
| technical-writing | Diátaxis + Google dev style + STE + Global English for docs/PRs/commits |

### Design / parallelism
| skill | purpose | principle |
|---|---|---|
| architect | Sketch types, signatures, module shape before code; stays in loop (runs arena for one-way doors) | foundational thinking |
| arena | N candidates (default 3 models from different vendors) same prompt, each in own worktree; rubric; cross-vendor judge; pick base; hand-graft best parts of losers; verify | exhaust design space |
| swarm | N parallel workers over slices or races; PASS/ISSUES/BLOCKED; drop results missing SHAs/method; one report | guard context, build the lever |
| interrogate | Adversarial multi-model review; each finding must be proven by a run; parent reruns each command; report only, no fixes | prove it works |
| blast-radius | What else a change could break; prove the one safety fact by running code | prove it works |

### Build / clean / verify
| skill | purpose |
|---|---|
| tdd | Failing test first, only when asked or there is a cheap local target |
| no-comments | Spawn Comment Sicko agent (deletes narration comments, flags `MUST KILL` symbols), fix accepted findings, offer encodings for claimed constraints |
| typescript-best-practices | TS syntax grounding of type-system discipline |
| benchmark-checklist | Vet a measured number (limiter, tuning, errors, repeatability, relevance, did the work happen) |
| create-verification-skill | Generate project-local `verify-<app>` skill + feature map (see §3) |
| maintain-verification-skill | Periodic drift pass: parallel source readers per feature, one live session, at most one PR of proven corrections |
| create-/maintain-formal-verification-skill | Pick highest-cost/least-tested property (races, retries, state machines, parsers), verify with fitting tool (TLA+, Lean, etc.), generate recheck skill; later classify failures as model drift vs code bug |
| statechart | Check TLA+ (TLC) or Lean 4, render Mermaid, shortest bug paths; ships a TS compiler under scripts/ |
| make-bot-ui | Custom page whose buttons POST to a Grok Bot webhook; sender key stays server-side; Tailscale |

### 24 principle-* skills (one rule each; poteto-mode indexes them inline, says "read the leaf in full" before applying)
Core: laziness-protocol (bias to deletion, smallest change), foundational-thinking (data structures first), redesign-from-first-principles (as if requirement was there day one), attack-the-premise (2+ failed fixes on one premise -> test the premise), subtract-before-you-add, minimize-reader-load (collapse one-caller wrappers), outcome-oriented-execution (no throwaway compat states), experience-first, exhaust-the-design-space (2-3 prototypes), build-the-lever.
Architecture: model-the-domain, boundary-discipline, type-system-discipline, make-operations-idempotent, migrate-callers-then-delete-legacy-apis, separate-before-serializing-shared-state.
Verification: prove-it-works, fix-root-causes ("a guard is a fix only when the state it handles is legitimate"), sequence-verifiable-units, test-behavior-not-implementation, explain-the-number.
Delegation: guard-the-context-window, never-block-on-the-human.
Meta: encode-lessons-in-structure.

**build-the-lever** (matches the codemod/subagent-skill tweet theme): bar is triviality, not repetition; do first unit by hand, build tool, rerun it on that unit; "A deterministic tool beats fan-out. When you do fan out, write the recipe, the verification contract, and the fences as one skill the delegates read and cannot edit." No script/codemod/delegate skill in the diff means you didn't apply it. Smallest script, never a framework.

Agents: `poteto-agent` (delegate wrapper; must read poteto-mode SKILL.md in full first; fresh per task) and `comment-sicko` (read-only, comedic persona, strict keep-list for comments).

## 2. How /poteto-mode routes
1. Runs in the chat that receives it (that chat owns playbook, todo list, every spawn). Non-negotiables: first message restates goal + smallest change; reply names each principle that shaped a decision (only ones whose leaf was read this session).
2. Trigger table: fork settleable by running -> Prototype playbook, not a question; code -> name data shape first; across function boundary -> architect; fan-out -> swarm; bakeoff -> arena; contested design -> interrogate; prose -> unslop; docs/PR/commits -> technical-writing; before commit -> deslop; before review -> no-comments; shipping UI/CLI -> control-ui/control-cli; measured number -> benchmark-checklist; PR status -> Babysit; landing -> Shipping; long/unattended -> show-me-your-work.
3. "Match the task to a playbook and open its steps at `playbooks/<title>.md`... Copy its steps into the todolist tool first." No fit or large/cross-cutting/unattended -> figure-it-out.
4. 22 playbooks (each opens with "You own X"): Investigation (read-only, cited output), Bug fix (repro yourself, every shipped line traces to runtime evidence, revert what refuted hypotheses motivated), Perf issue (baseline trace; 7 perf mantras "Don't do it ... Do it cheaper"), Hillclimb (one change, one measurement, keep or revert), Runtime forensics, Trace forensics, Feature (trace, architect, 4-item "throughput checkpoint": blocking first steps / independent workstreams / shared mutable state / smallest...), Refactoring (pin behavior contract with characterization test first), Prototype (throwaway; inverts laziness bar), Visual parity (image-diff baseline, no harness tampering), Authoring a skill ("When in doubt, delete. Keep only prose that changes a decision."), Eval (blinding rules: no "eval/test/judge..." words visible to candidate, grade code shape not self-report), Babysit (modes drive/threads-only/check; `scripts/watch-pr` TS watcher; never rebase/force-push), Shipping (one verifier per PR posts PASS/PASS+NOTES/FAIL; patch-id rule), Autonomous run (exit condition as checkable predicate; /loop wake via watcher subagent or heartbeat), Autopilot-full (one owner per PR, independent swarm verifies, nothing merges until proven), Autopilot-stack (same, stop at verified), Session pickup (read prior transcript in a subagent), Pause safely (wip commit + off-context resume note), Multi-phase plan (plan file with PR ids, dependency graph, files each touches; plan only), Worktree cleanup (`scripts/worktree-audit.sh` classifies worktrees), Opening a PR (worktree off trunk; title `type(scope): subject`; body <40 lines, headings Why / What changed / Scope / Tradeoffs / Blast Radius / Verification; open ready, not draft).

## 3. Notable mechanics
- **Autonomy**: "Just do it" for reversible work; always pause for force-push to shared branch, deploys, data deletion, customer messages. "No is an acceptable answer" (candor over sycophancy).
- **Subagents**: poteto-agent for delegates; every kickoff's first line `Read <path>/worker.md before anything else.` (worker.md propagates operator rules since skills only load by slash command: bar in kickoff is the whole bar; no extra gates; never ask the user a question tool; PR format). Background by default, file pointers not inlined context, explicit model per role. Fresh subagent per round (resume only for state that is costly to move). "You own every subagent's work. Review the diff and write your own summary. A second opinion is the same prompt on another vendor's model." Verification runs on the cheaper "swarm workers" model. Per-role model rule; no role above xhigh; Fable only if named or after two Opus failures.
- **Worktrees**: arena/interrogate/figure-it-out give each worker its own worktree (separate-before-serializing); Claude Code mapping `environment: "cloud"` -> `isolation: "worktree"`; Opening a PR from a worktree off trunk; worktree-audit script.
- **Review loops**: interrogate (proof-by-run findings, parent reruns), arena cross-judge from a different vendor, no-comments/Comment Sicko, deslop before commit, Shipping verifiers, Babysit, bot comments "judge each on its merits".
- **create-verification-skill**: "Interview the repo, not the user" (surface, run, drive, observe, isolate); fix broken checkout first; write `.cursor/skills/verify-<app>/SKILL.md` with sections Launch (ready = usable from empty data dir, teardown), Doctor (read-only "worth driving?" check), Drive (real selectors, stable handles), Evidence (real user path, side effects, mocks only at prod boundaries), Cleanup (kill only what you started; evidence survives), Helpers (executable, invocation shown); seed `features/` map (3-5 features, README index, 4 H2s per feature); then execute the generated skill end to end once ("A generated skill that was never executed is a draft"); point at maintain-verification-skill.
- **no-prose / ablation**: delete prose that restates code; convert enforceable claims to types/lints/tests (verify each fails on a real violation, delete the prose, no duplicates); keep operational/security guardrails until enforcing code exists; shrink always-on AGENTS.md/CLAUDE.md, move judgment to on-demand skills. Then blinded ablation: 1-2 real tasks with objective rubric + probe tests; pre-register prune rule (e.g. drop larger text unless median beats smaller by >=2 points, no probe regressions); 3 replicates x conditions A full / B domain-only / C minimal root only; audit transcripts for actual file opens and leaks; grade blinded diffs with probes + other-vendor judge, counterbalanced; delete what fails; encode recurring failures as checks, not prose.
- **Reply style**: short declarative sentences, no long dash, no colon as connector; lead with what changes for the user; label claims measured/inferred/guess; "Never hand the human a check you could run."
- **Hooks**: pstack ships **no hooks** (no hooks.json or hook config). Enforcement is via skills, scripts, CI and the setup-pstack always-applied rule. The only hook mentions are in make-bot-ui (webhooks) and docs.
- **No planning skills by design**: "i don't believe in planning. the best spec is code." Prototype instead of asking.
- Claude Code adapter (`docs/harness/claude-code.md`): Task->Agent, AskQuestion->AskUserQuestion, todolist->TodoWrite, run a pstack skill = Read its SKILL.md (Skill tool refuses most since model invocation disabled), model slugs -> `model: opus` + `effort: xhigh`, non-Claude slugs -> omit model, `.cursor/rules/*.mdc` -> CLAUDE.md, transcripts -> `~/.claude/projects/<slug>/*.jsonl`.

## 4. Gaps
- x.com posts 2097732320606507506 and 2059870196559700428 unreadable (HTTP 402); "Pt. 1" not found. Pt. 2 content known only from poteto.fyi summary.
