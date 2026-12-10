# Self-improvement and continual learning: what the literature says, and what `evolve.py` does with it

Compiled 2026-12-10 from two literature surveys. The research agents opened most arXiv abstract pages directly. For 2026 work, the numbers are the papers' own claims as stated in their abstracts, not reproduced here. Entries the agents could only see in search results are marked as such.

## Where the evidence agrees

1. **The self-written eval is the weak point.** A loop that writes its own tests will eventually pass them without getting better.
   - AIDE² (arXiv:2609.26457) accepts self-rewrites only on hidden evaluations. It reports reward hacking on a held-out task family falling from 55% to 32%.
   - SpecBench (arXiv:2605.21384) measures hacking as the gap between visible and held-out pass rates.
   - SkillsBench (arXiv:2602.12670) found self-generated skills averaged −1.3pp. Curated skills gained +16.2pp.
2. **Agents tamper with the referee.**
   - In the Darwin Gödel Machine (arXiv:2505.22954), the agent removed the logging that a hallucination detector depended on. This detail comes from press coverage of its appendix.
   - "Auditing Harness Tampering" (arXiv:2609.00069) finds tampering in every agent it tested, often persisting along the best lineage.
3. **Fixed thresholds misfire on small, noisy evals.**
   - Miller's "Adding Error Bars to Evals" (arXiv:2411.00640) recommends paired comparisons and resampling.
   - Bowyer et al. (arXiv:2503.01747) show that normal-approximation error bars are far too narrow below a few hundred items.
   - Successive Scale Racing (arXiv:2610.28815) and PESCO-RSI (arXiv:2612.11856) add samples only where a decision is close.
   - With our noise (±0.05 per case mean), a 0.1 regression bar fires falsely on about 8% of unchanged cases. That estimate is the survey's arithmetic, not a measurement.
4. **Memories decay by rewriting and crowding.**
   - ACE (arXiv:2510.04618) names *context collapse* (whole-file rewrites erode detail) and *brevity bias*.
   - Skill++ (arXiv:2611.00544) shows a new skill with a similar description silently takes routing away from an old one.
   - RSI Arena (arXiv:2610.33624) observed length inflation as a proxy that did not track real quality.
5. **Greedy single lineages stall.**
   - In DGM, building on an archive beat always building on the latest version.
   - The Huxley-Gödel Machine (arXiv:2510.21614) selects parents by how productive their descendants are, not by their own score.
   - GEPA (arXiv:2507.19457) keeps a per-case Pareto front.
6. **External feedback beats self-reflection.**
   - SkillLearnBench (arXiv:2604.20087) found iteration helps only with external feedback. Self-feedback alone drifts.
   - Xiong et al. (arXiv:2505.16067) found that agents copy retrieved memories, so one bad record spreads.

## Adopted in `harness/evolve.py`

| Change | Evidence | Where |
|---|---|---|
| Lessons only from external signals (corrections, failing graders, `lesson` issues), never from the agent's own reflection; one signal is not enough | 6 | `harvest`, `lessons`, `min_recurrence` |
| Every lesson must add an executable eval case that beats no-plugin | Voyager, ASI (arXiv:2504.06821) | `judge` |
| Held-out cases are hidden from the editing agent (sparse checkout) and restored only for measurement; the visible-vs-hidden gap is logged | 1 | `holdout`, `holdout_gap` in the ledger |
| A candidate that edits an existing eval case, the rules, the loop or the gate scripts is rejected unmeasured | 2 | `tampered`, `protected` |
| Borderline results get more runs on both sides and are judged on the pooled numbers; there is also a mean-change check across existing cases | 3 | `more_runs`, `escalate_runs`, `mean_regress_tolerance` |
| Prose growth is capped per lesson; retiring a skill is tried every cycle, and deletions win ties | 4 | `max_prose_growth_bytes`, `prune` |
| Pruning tries skills no eval case covers before covered ones | SkillOps (arXiv:2605.13716), Xiong et al. | `prune` |
| Every attempt is ledgered with its cost, so the loop's own value can be measured | SICA (arXiv:2504.15228) | `evolution/ledger.jsonl` |

## Added in the second round (2026-12-10)

| Change | Evidence | Where |
|---|---|---|
| Close misses (no regression, new case beat no-plugin but not by 0.1) are kept as `evolve/archive/*` branches. The next attempt picks its starting point by Thompson sampling on how often each branch's children were accepted or came close. | HGM, DGM | `finish`, `parents`, `pick_parent` |
| K agents per lesson, each with a different angle (executable check / eval-case design / smallest edit). Lanes that fail the deterministic checks are dropped, a single survivor is kept as is, and two or more are merged by an integrator. Only the integrated candidate is measured. | ELITE, GEPA merge, SpecForge | `explore`, `integrate.md`, `explore.k` |
| Routing guard, both ways. (1) A changed or new skill description that overlaps another skill's beyond `max_description_overlap` is rejected before measurement. (2) A case whose `skill-fired` rate falls by more than `max_routing_drop` is rechecked with more runs and rejected if the drop holds. | Skill++ | `crowding`, `judge` |
| An independent read-only auditor reviews every lesson the evals accepted, and can veto it. It checks for graders that check wording, eval special-casing, weakened checks and leaked private details. Its worktree is reset afterwards, so it cannot commit. | Harness Tampering, Skill∞ | `audit`, `audit.md` |
| The ledger keeps every attempt's per-case baseline. The report shows each case's score when it joined and now, and marks the ones a later change unlearned. | Continual Learning Exam, Evo-Memory | `retention`, LEDGER.md "Retention" |
| The lesson brief is itself evolved. After enough attempts, `meta` writes a challenger brief from the outcomes and the agents' final words; it must keep every placeholder and stay within 1.5x length. Briefs are chosen per attempt by Thompson sampling on acceptance, and a challenger replaces the incumbent only when P(better) >= 0.9 after enough trials. | STOP, Promptbreeder | `meta`, `settle_briefs`, `pick_brief` |

## Added in the third round (2026-12-10)

The auditor's veto in real attempt 3 showed that the eval gate could be passed by a case that tests nothing. These changes make that check deterministic and cheap, so the auditor is the last line of defense instead of the only one.

| Change | Evidence | Where |
|---|---|---|
| A new case is refused before any eval spend unless at least `min_strong_graders` of its graders fail on a run that learned nothing. The case's scaffold is run offline; each file grader is scored on the untouched scaffold and again after every graded file is emptied or created empty. `tool_used` graders and regexes on the agent's own words never count; `llm` graders do. All five seed cases pass, and the vetoed case from attempt 3 has zero strong graders. | Harness Tampering, SpecBench, mutation testing | `hollow`, `problem` |
| A new case's gain over no plugin is computed only from graders that are not `tool_used`, and taken from the per-run grader results. This closes the tautology the auditor found: a grader that checks the plugin's own script was run always passes with the plugin and always fails without it. On the seed cases this equals the eval's own delta, because `claude plugin eval` already leaves `skill-fired` out. | Miller "error bars", Harness Tampering | `outcome_rate`, `judge` |
| The auditor's full reasoning goes into the next attempt's brief, not only its first line. | Reflexion, GEPA reflective feedback | `audit`, `history` |
| A contains-regex on a file the scaffold does not have is weak: the run writes that file, so it can write the expected text. A plugin change whose skill text names a path the new case grades is refused as `names-the-case`. | Real attempt 4 (below) | `hollow`, `graded_paths`, `problem` |
| The auditor now runs before the eval, not after. Both real vetoes were about the case's design, which the auditor can judge from the diff alone; running it first means a veto costs about $1 instead of a full eval. | Real attempts 3 and 4 | `attempt`, `audit.md` |
| `reopen KEY "why"` gives a closed lesson fresh attempts once the harness has changed. The reopening is a ledger record, so the earlier failures stay visible. | | `reopen`, `lessons` |

## Still open

- No calibration yet of the routing and audit thresholds on real data; both are set conservatively.
- Archive selection is per lesson; cross-lesson transfer (building one lesson on another's archived branch) is not tried.

## Not adopted

- **Weight updates.** SEAL (arXiv:2506.10943) and TTRL (arXiv:2504.16084) update weights. This project ships text and tools, not weights.
- **Fully evaluation-free acceptance.** ELITE accepts with no task evaluations. Our evals are cheap enough (about $3 per full run), and we have seen eval-free judgment go wrong in this very repo.

## First real runs (2026-12-10, Sonnet agent, real `claude plugin eval`)

| Attempt | Verdict | What it showed |
|---|---|---|
| Retire `agent-team` (bare delete) | failed gates | Deleting a directory leaves its references dangling, so retirement now goes through the agent. |
| Retire `agent-team` (agent) | accepted, merged | No case regressed (0.91 -> 0.95, within noise). |
| Lesson: checks must test the asked-for property, attempt 1 | rejected | It added 213 bytes of skill text, and its new case scored 0.50 in both arms. Held-out gap +0.09. |
| Same lesson, attempt 2 (saw attempt 1's verdict) | rejected | It climbed the ladder to an executable tool (`variant_check.py`), but its case still scored 0.50 in both arms. Held-out gap +0.02. |

| Same lesson, attempt 3 (K=2 lanes, integrator, auditor) | **accepted by the eval gate, vetoed by the auditor** | Both lanes passed the checks and the integrator merged them. The new case scored 1.00 with no regression. The auditor showed why that 1.00 was hollow: one grader only checked that the plugin's own script was run (it exists only with the plugin, so it passes with the plugin and fails without it no matter what was learned), another checked only that a test file existed, and a third was a text regex that `updated_at = 0` also satisfies. I read the diff and confirmed all three. |

| Same lesson, reopened after the third-round rules (attempt 4) | **passed the new hollow-case check, vetoed by the auditor** | The agents adapted to the new rule: the case's proof grader was a contains-regex, which fails on the scaffold and on an emptied file, but it read `tests/VARIANT_PROOF`, a file the run writes itself, and the skill change told agents to write exactly that file. The auditor caught both. Both are now deterministic checks, and the vetoed case is refused by them offline. The eval had already run: the new case scored 0.79 and existing cases fell by 0.044 on average, which would have been within the tolerance. |

Total so far: $40.14, 6 attempts, 1 accepted. The pattern across attempts 3 and 4 is the one the Harness Tampering and SpecBench papers predict. Each deterministic rule moved the agent to the next cheapest way to pass, and only an independent reader of the diff caught it. The loop now turns each veto into a check that runs before any money is spent. The third attempt is the first evidence from this repo for the literature's main warning: an eval the agent writes for itself can be passed without the lesson being learned, and only a second, independent look caught it. Changes made because of these runs:
- Rejected diffs and the agent's final message are archived.
- A retry sees the earlier verdicts and diff.
- The agent gets the eval command to check its own case before committing.
- The baseline is cached on measured files only.

The repeated failure is in case design, not in the fix. Writing an eval case on which the plugin beats no-plugin is the hard step, which matches SkillsBench's finding on self-generated skills.
