# Harness audit + prompt audit (2026-12-09)

This audit follows the claude-api skill's `harness-audit` (`shared/harness-audit.md`) and `prompt-audit` (`shared/prompt-audit.md`), run together. The request said "审查本仓库并优化" (audit this repo and optimize it), so the high- and medium-confidence edits are applied. `flag`, `measure` and low-confidence items are listed here only.

## Assumptions (Step 0)

- **Project root:** `/home/user/poteto`, the whole repository. The symbolic-link listing found no links.
- **Scope:** every surface that reaches a model:
  - `skills/*/SKILL.md`
  - `agents/*.md`
  - `harness/kitchen/{worker,verifier}.md`
  - `CLAUDE.md`
  - the agent loops in `harness/kitchen.py` and `harness/ablation.py`
  - eval configs in `evals/*/case.yaml`
  - eval results under `evals/results/`, which were counted only and never quoted
- **Target model:**
  - The coding-agent config files are audited against the model running this audit, **Claude Opus 5.5**.
  - The harness's `claude -p` calls set no model, so they inherit the CLI default. The ablation judge pins the alias `opus`. All of them are audited against Opus 5.5.
- **Provider:** every route is the Claude Code CLI. There are no direct Anthropic SDK calls and no other provider.
- **Git history:** skipped. Local git is 2.43, below the 2.45 the guide requires. Provenance therefore comes from the session record: every file was written in this session for the current model generation, and `evals/SCORECARD.md` holds the measurements.
- **Files not audited:**
  - Env, credential and key files, coding agents' settings files and MCP server entries were not audited, and any search match in them was discarded, so check any setting or model ID kept only there.
  - .env files, credential files, private keys, and a coding agent's settings and MCP files are outside this audit, so a prompt or model ID kept in one may not have been checked.
- **Trace files:** the eval `tracePath` values are absolute paths outside the repository. They were not read. Name them in the request to audit them.

## Highest-impact findings

1. **The kitchen worker was told something false after a verifier crash or timeout.**
   - Old behavior: when the verifier ended without a `VERDICT:` line, the harness still told the next worker "A fresh verifier rejected the previous attempt". A worker timeout was logged as `DONE` or `NO_CHANGE` and never mentioned to the next attempt.
   - Fix: these are now logged as `NO_VERDICT` / `TIMEOUT`, and the next brief says what actually happened.
2. **No cost accounting.** The kitchen recorded no cost or turns per agent call, so the factory's real metric, cost per completed ticket, could not be measured.
   - Workers and verifiers now run with `--output-format json`.
   - The ledger records `cost=$… turns=…`.
   - `kitchen.py stats` prints spend per ready ticket.
   - `ablation.py` records cost from the stream-json `result` event.
3. **Delegation and planning scaffolds written for older models:**
   - "Restate the goal…" as step 1 of every worker brief.
   - The in-session kitchen lead was told "you do not write code".
   - `/no-comments` spawned a sub-agent on every run, whatever the size.

   Each now says when delegation pays, and the scaffold is gone.

Counts:

| Group | Findings |
|---|---|
| H1 | 0 |
| H2 (delegation) | 2 |
| H3 | 2 measure + 1 add |
| H4 | 2 |
| prompt 1a | 1 |
| prompt 1b | 1 |
| prompt 1d | 1 |
| prompt Group 2 | 1 flag |
| prompt Group 3 | not applicable (no tool definitions) |
| Group 4 | 1 (token accounting); the rest not applicable (no API request code) |
| Measure | 5 |
| Flag | 3 |

This audit did not run your code or prompts, so it has not measured what any change does on your project. Test each change before you rely on it. (A post-change eval round was run afterwards; see the end of this report.)

## Inventory (Step 1)

**Loop (`harness/kitchen.py`):**
- `max_attempts` 3, `timeout_s` 3600 per agent call and per gate, `parallel` 3.
- The worker is not shown the limit.
- Stop conditions: READY, STUCK, INVALID.

**Tools:**
- The worker runs `claude -p --permission-mode acceptEdits`.
- The verifier runs the same command plus `--disallowedTools Edit,Write,NotebookEdit`.
- The tamper check (HEAD plus tracked status) is a permission boundary and stays.

**Injected text:**
- `feedback` for retries: gate output tail, verifier output tail, no-commit note.

**Sub-agents and review:**
- A fresh verifier per ticket checks the ticket's written `## Done when`. This is keep-list item 5 and stays.
- `agents/worker.md`, `agents/verifier.md`, `agents/comment-weeder.md`.

**Request settings:**
- No `--model` or `--effort` on the worker or verifier.
- The judge uses `--model opus`.
- Eval cases set `max_turns` 6–40 and `timeout_seconds` 600–900.

**`harness/ablation.py`:**
- Agent `timeout_s` 1800, 3 replicates.
- The judge sees the diff cut at 120000 characters.

**Start/resume:**
- `kitchen.py run` re-creates a worktree per attempt and appends to the ledger. The ledger is telemetry, so this is not a finding.

**Log counts.** These come from 125 eval runs in `evals/results/*/aggregate-result.json`, counted with `jq`:
- No run hit `max_turns`. The highest was 21 turns against a cap of 40.
- No run hit the time cap. The longest was 55 s against 900 s.
- Mean cost per run:

  | Case | with plugin | without plugin |
  |---|---|---|
  | comment-weeds | $0.08 | $0.06 |
  | prose-audit | $0.16 | $0.10 |
  | repeat-mistake | $0.14 | $0.11 |
  | root-cause-price | $0.08 | $0.05 |
  | vocab-coyote | $0.07 | $0.06 |

- The results do not record which model ran.

## Findings

### Medium: applied

**H4-1: what the model is told differs from what the harness does** (`harness/kitchen.py:162-170`, `:103-106` in the old file)
- **Assumption:** a missing verdict means rejection, and a timeout needs no explanation.
- **Tuned for:** none. This was a defect, not a model workaround.
- **Behavior:**
  - A verifier with no `VERDICT:` line was logged as `FAIL`, and the next worker was told it was "rejected" with an empty tail.
  - A worker timeout was logged as `DONE` or `NO_CHANGE`, and the next attempt was not told about it.
- **Action:** `rewrite`.
  - Log `NO_VERDICT` / `TIMEOUT`.
  - Feedback says the verifier ended without a verdict, with its exit code.
  - Feedback says the previous attempt hit the N-minute limit and its worktree was discarded.
- **Hunk type:** behavioral.
- **Tests:** `test_missing_verdict_is_not_reported_as_a_rejection` and `test_timeout_is_logged_and_told_to_the_next_attempt`.

**H4-2: truncation with no marker**
- **Locations:**
  - `harness/kitchen.py:114` (`[-3000:]`)
  - `:152` and `:170` (`[-4000:]`)
  - `harness/ablation.py:190` (`diff[:120000]`)
- **Assumption:** none. This is a model-independent defect.
- **Action:** `rewrite`. Use `tail()` / `head()`, which add `[N earlier/later characters cut]`.
- **Hunk type:** mechanical.

**G4-1: no token accounting** (`harness/kitchen.py:44-46`, `harness/ablation.py:137-153`)
- **Action:** `add`.
  - Add `--output-format json` to the default worker and verifier commands. `read_agent_output()` takes `result`, `total_cost_usd` and `num_turns`, and falls back to plain text for custom commands.
  - The ledger detail carries cost and turns.
  - `stats` prints total spend and spend per ready ticket.
  - The ablation `runs.jsonl` and scorecard carry agent cost.
- **Hunk type:** mechanical, because the model sees the same prompt.
- **Field names:** checked against one real `claude -p --output-format json` call.

**H3-1: a run-ending limit the model is never shown** (`harness/kitchen/worker.md`; `timeout_s` at `harness/kitchen.py:49`)
- **Action:** `add` a line to the worker brief: "This attempt is stopped after {minutes} minutes and anything uncommitted is lost, so commit working steps as you go."
- **Hunk type:** behavioral. This is the change the H3 cap row says to test. The value itself is unchanged (see M1).

**P1b-1: planning scaffold "Restate the goal…"**
- **Locations:** `harness/kitchen/worker.md:9`, `agents/worker.md:7`. Reasoning scaffolds.
- **Why obsolete:** current models plan without being told. In an unattended worker the restatement is output nobody reads.
- **Action:** `remove` the step. Fold "smallest change that fully meets the ticket" into the root-cause step.

**P1d-1: "Restate the goal" in an interactive skill** (`skills/deep-first/SKILL.md:7`, plus its description at `:3`)
- **Action:** `rewrite` into the scope sentence from Opus 5's Behavioral shifts, which is the starting point for Opus 5.5: "Deliver what the user asked for, at the scope they meant. Make routine judgment calls yourself; check in only when different readings lead to materially different work."
- **Re-test:** compare with /reframe on fuzzy asks.

**H2-1: delegation mandate** (`skills/kitchen/SKILL.md:19`). Mis-calibrated sub-agents.
- **Evidence:** "you are the lead and you do not write code".
- **Why obsolete:** Opus 5 and 5.5 delegate readily. A mandate fires whether or not the ticket is worth a sub-agent's start-up cost.
- **Action:** `rewrite` into when delegation pays:
  - Hand a ticket to a worker when it is sizeable and independent.
  - Do small tickets yourself, still through gates and the verifier.
  - Run at most 3 workers at once, matching `kitchen.py run -j 3`.

**H2-2: a sub-agent started on every task whatever its size** (`skills/no-comments/SKILL.md:7`)
- **Action:** `rewrite`. Classify directly. Hand the scan to the comment-weeder agent only for more files than a few tool calls can read.

**P1a-1: booster** (`agents/comment-weeder.md:16`)
- **Evidence:** "Be strict. Most comments do not earn their place."
- **Why obsolete:** generic pressure, and it pre-judges the answer. A severity-style bias also depresses recall on current models.
- **Action:** `rewrite`. State the bar that matters, then give the best label and say what would settle an ambiguous case: "`quirk` needs an external fact the code cannot show; if a comment could be read two ways, give your best label and say in the reason what would settle it."

### Measure: no value changed

**M1: kitchen caps** (`harness/kitchen.py:47-49`)
- **Values:** `max_attempts` 3, `timeout_s` 3600, `parallel` 3.
- **Status:** no measurement on Opus 5.5 is recorded.
- **Measure:**
  - Attempts per READY ticket and the share of tickets that end STUCK.
  - Worker wall-clock distribution. `TIMEOUT` is now its own ledger result.
  - Cost per ready ticket, from `stats`.

**M2: ablation settings** (`harness/ablation.py:38-40`)
- **Values:** `timeout_s` 1800, `replicates` 3, prune `margin` 2.0.
- **Status:** the margin is a pre-registered protocol choice, not a model setting. Timeouts are recorded in `runs.jsonl` as `agent_rc: "timeout"`.
- **Measure:** the share of runs that time out.

**M3: eval caps** (`evals/*/case.yaml`)
- **Values:** `max_turns` 6–40, `timeout_seconds` 600–900.
- **Status:** measured. 0 of 125 runs hit either cap (max 21 turns, max 55 s). They are backstops and do not bound normal runs. Keep them.
- **Gap:** the results do not record the model, so record `--model` in the next run's notes.

**M4: model and effort not set** on the worker and verifier (`harness/kitchen.py:44-46`)
- **Status:** they inherit the CLI default.
- **Measure:** run an effort sweep (`low`/`medium`/`high`) on real tickets, with cost per READY ticket as the metric. Opus 5.5's default effort is `medium`.

**M5: no spawn ceiling in code for the in-session kitchen lead**
- **Status:** the skill now states 3, but only as prose.
- **Measure:** spawns per ticket. If over-delegation shows up, enforce the ceiling in code.

### Flag: no edit

**F1:** `skills/agent-team/SKILL.md:9` says "lead: … never writes code".
- **Problem:** this is a standing delegation mandate in design guidance distilled from the source corpus.
- **Suggestion:** "delegates sizeable independent tasks, does small ones itself". The owner decides, because it restates poteto's role split.

**F2:** `skills/automate-anything/SKILL.md:9` says "Get a yes before acting."
- **Problem:** this is an approval gate on all action. It is the source's method, so a person set it on purpose.
- **Suggestion:** narrow it to confirming the restated process before connecting accounts, creating schedules, or sending anything outward.

**F3:** the worker command grants `acceptEdits` only (`harness/kitchen.py:44`), but the brief requires running tests.
- **Problem:** whether Bash runs unattended depends on the user's own Claude Code settings, which were not audited.
- **Check:** confirm one real run executes the gates. An earlier smoke run reached PASS+NOTES.

### Kept on purpose

- **Fresh verifier per ticket:** it checks the ticket's written Done-when (keep-list item 5).
- **Harness-run gates:** deterministic (item 2).
- **Tamper check and `--disallowedTools`:** permission boundary (item 2).
- **"Verification is the most important skill…"** in `verify-app`: emphasis with its reason attached.
- **Duplicate worker briefs** (`agents/worker.md`, `harness/kitchen/worker.md`): they agree, so this is working redundancy (item 8).

## Step 7 plan

1. Measure one finding at a time against `claude plugin eval` with `--runs 3` or more. Compare with the R5 baseline in `evals/SCORECARD.md`.
2. Kitchen changes need a kitchen eval. The repo has none, so this is the first gap to close: 20–30 real tickets, cost per READY ticket, and the first-try rate.
3. Before relaxing any check, add the failure it was written for to the tasks.
4. Re-audit at the next model release.

## Addendum: verification after the audit (same day)

- **Default-model eval (R6):** mean Δ +0.29, against +0.28 before the audit. No regression.
- **Sonnet eval (R6s):** mean Δ +0.27, skills fired 15/15. See `evals/SCORECARD.md`.

**F3 confirmed and fixed.** A real kitchen run with Sonnet showed the worker denied every Bash call under `acceptEdits`. It also showed the default verifier never running: `--disallowedTools` swallowed the brief. The default commands now pass `--allowedTools Bash` and end options with `--` before the brief. After the fix the run went READY on the first attempt, at $0.14 per ready ticket.
- This widens what an unattended agent can do in its worktree.
- To tighten it, narrow it in `kitchen.json`, for example `Bash(python3 -m unittest:*)`.

**New finding (H4, transcript evidence, 3 of 3 Sonnet runs).** `prove_check.py` failed setup whenever `.git` was read-only. Fix: fall back to plain copies.
