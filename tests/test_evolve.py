import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))

import evolve  # noqa: E402

FAKES = ROOT / "tests" / "fakes"


def sh(*cmd, cwd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def user_line(text, **extra):
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}, **extra}) + "\n"


def make_repo(budget=100, **extra):
    d = Path(tempfile.mkdtemp())
    blurbs = {"alpha": "Use when money math rounds wrong in refunds and invoices",
              "beta": "Use when a flaky browser test times out waiting for the network"}
    for skill, blurb in blurbs.items():
        (d / "skills" / skill).mkdir(parents=True)
        (d / "skills" / skill / "SKILL.md").write_text(f"---\nname: {skill}\ndescription: {blurb}\n---\n")
    shutil.copytree(ROOT / "harness" / "evolve", d / "harness" / "evolve")
    for case in ("old", "sealed"):
        (d / "evals" / case).mkdir(parents=True)
        (d / "evals" / case / "case.yaml").write_text(f"name: {case}\n")
    (d / ".gitignore").write_text(".evolution/\nevals/results/\n")
    talk = d.parent / f"{d.name}-transcripts"
    talk.mkdir()
    (talk / "headless.jsonl").write_text(user_line("You are a verifier. Don't trust the diff, run it again."))
    (talk / "s.jsonl").write_text(
        user_line("Add a refund endpoint")
        + user_line("no, don't use float for money again, use Decimal")
        + user_line("you used float for money again, use Decimal please")
        + user_line("<system-reminder>don't do this</system-reminder>")
        + user_line("don't touch it", isSidechain=True)
        + json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "no, wrong"}]}}) + "\n"
        + user_line("great, ship it"))
    (d / "evolution").mkdir()
    (d / "evolution" / "config.json").write_text(json.dumps({
        "sources": {"transcripts": [str(talk)], "eval_results": "evals/results"},
        "gates": "test ! -e BROKEN",
        "agent_cmd": [sys.executable, str(FAKES / "evolve_agent.py"), "{brief}"],
        "measure_cmd": [sys.executable, str(FAKES / "evolve_measure.py")],
        "rule": {"min_recurrence": 2, "max_attempts": 2, "regress_tolerance": 0.1, "new_case_min_score": 0.67, "new_case_min_delta": 0.1,
                 "escalate_runs": 6, "mean_regress_tolerance": 0.05, "max_prose_growth_bytes": 2000},
        "holdout": ["sealed"],
        "budget_usd": budget,
        "protected": {"always": ["evolution/*", "harness/evolve.py", "harness/evolve/*"], "existing": ["tests/*"]},
        "seed": 7, "meta": {"min_attempts": 1, "max_challengers": 1, "min_trials": 2, "promote_at": 0.9}}))
    if extra:
        cfg = json.loads((d / "evolution" / "config.json").read_text())
        for k, v in extra.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        (d / "evolution" / "config.json").write_text(json.dumps(cfg))
    sh("git", "init", "-q", "-b", "main", cwd=d)
    sh("git", "add", "-A", cwd=d)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init", cwd=d)
    return d


class EvolveTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"FAKE_COUNTER": tempfile.mkdtemp(), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                                                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_harvest_keeps_only_the_users_own_corrections_and_clusters_repeats(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        self.assertEqual(ev.harvest(), 2)
        self.assertEqual(ev.harvest(), 0)
        lessons = ev.lessons()
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(lessons[0]["signals"]), 2)

    def test_a_taught_lesson_is_ready_at_once_and_survives_harvest(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        key = ev.teach("Hidden checks must test the asked property, not one implementation")
        ev.harvest()
        self.assertIn(key, [c["key"] for c in ev.lessons()])

    def test_failed_eval_graders_with_the_plugin_count_only_from_the_latest_run_of_each_case(self):
        d = make_repo()
        for name, passed in (("r1", False), ("r2", False), ("r3", True)):
            out = d / "evals" / "results" / name
            out.mkdir(parents=True)
            grader = {"name": "fixed", "passed": passed, "scored": True, "explanation": "still there"}
            runs = [{"startedAt": f"{name}{i}", "graders": [grader]} for i in range(2)]
            (out / "aggregate-result.json").write_text(json.dumps({"cases": [{"name": "old", "arms": {"with": runs}}]}))
            ev = evolve.Evolution(d)
            ev.harvest()
            keys = {c["key"]: len(c["signals"]) for c in ev.lessons()}
            self.assertEqual(keys.get("eval:old:fixed"), None if passed else 2, name)

    def test_a_lesson_that_pins_itself_with_a_winning_eval_case_is_merged(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "accepted", rec["why"])
        self.assertTrue(rec["merged"])
        self.assertIn("evolve: Check money math", subprocess.run(["git", "log", "-1", "--format=%s"], cwd=d, text=True, capture_output=True).stdout)
        self.assertEqual(ev.lessons(), [])
        self.assertEqual(rec["cost_usd"], 2.25, "agent $0.25 + candidate eval $1 + the baseline eval it needed $1")
        self.assertEqual(rec["holdout_gap"], 0.0)
        ledger = (d / "evolution" / "ledger.jsonl").read_text()
        self.assertNotIn("float for money", ledger)

    def test_evals_the_agent_ran_itself_are_billed_to_the_attempt(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_AGENT": "self-eval"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["cost_usd"], 2.65)

    def test_the_baseline_is_reused_while_only_unmeasured_files_change(self):
        d = make_repo()
        cfg = json.loads((d / "evolution" / "config.json").read_text())
        cfg["not_measured"] = ["notes.md", "evolution/*"]
        (d / "evolution" / "config.json").write_text(json.dumps(cfg))
        ev = evolve.Evolution(d)
        ev.baseline()
        (d / "notes.md").write_text("x")
        sh("git", "add", "-A", cwd=d)
        sh("git", "commit", "-q", "-m", "notes", cwd=d)
        ev.baseline()
        self.assertEqual(ev.unbilled, 1.0)
        (d / "skills" / "alpha" / "SKILL.md").write_text("changed")
        sh("git", "commit", "-qam", "skill", cwd=d)
        ev.baseline()
        self.assertEqual(ev.unbilled, 2.0)

    def test_without_apply_an_accepted_lesson_waits_on_its_branch(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        [rec] = ev.learn(limit=1, apply=False)
        self.assertEqual(rec["verdict"], "accepted")
        self.assertIsNone(rec["merged"])
        branches = subprocess.run(["git", "branch", "--list", rec["branch"]], cwd=d, text=True, capture_output=True).stdout
        self.assertIn(rec["branch"], branches)

    def test_a_lesson_whose_case_does_not_beat_no_plugin_is_rejected_and_its_branch_deleted(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_NEW_DELTA": "0"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "rejected")
        self.assertIn("gain", rec["why"])
        self.assertEqual(subprocess.run(["git", "branch", "--list", "evolve/*"], cwd=d, text=True, capture_output=True).stdout, "")
        self.assertEqual(len(ev.lessons()), 1)
        self.assertEqual(len(list((d / ".evolution" / "archive").glob("lesson-*.patch"))), 1)
        self.assertEqual([f.read_text() for f in (d / ".evolution" / "archive").glob("lesson-*.said.txt")], ["done"])
        seen = d.parent / f"{d.name}-brief"
        with mock.patch.dict(os.environ, {"FAKE_BRIEF": str(seen)}):
            ev.learn(limit=1, apply=True)
        brief = seen.read_text()
        self.assertIn("Earlier attempts at this lesson were rejected", brief)
        self.assertIn("+name: x", brief)
        self.assertEqual(ev.lessons(), [], "a lesson is retried at most max_attempts times")

    def test_gates_and_empty_attempts_are_recorded_not_measured(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_AGENT": "break"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "failed-gates")
        self.assertIsNone(rec["score"])
        with mock.patch.dict(os.environ, {"FAKE_AGENT": "nothing"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "no-change")

    def test_a_candidate_that_edits_an_existing_eval_or_the_rules_is_rejected_unmeasured(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        for mode, path in (("easier-old-case", "evals/old/case.yaml"), ("looser-rules", "evolution/config.json")):
            with mock.patch.dict(os.environ, {"FAKE_AGENT": mode}):
                [rec] = ev.learn(limit=1, apply=True)
            self.assertEqual(rec["verdict"], "tampered", mode)
            self.assertIn(path, rec["why"])
            self.assertIsNone(rec["score"])
            ev.ledger_path.write_text("")

    def test_held_out_cases_are_hidden_from_the_agent_but_still_measured(self):
        d = make_repo()
        seen = d.parent / f"{d.name}-seen"
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_SEEN": str(seen)}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(seen.read_text(), "old", "the agent saw the held-out case")
        self.assertEqual(rec["verdict"], "accepted", rec["why"])
        self.assertTrue((d / "evals" / "sealed" / "case.yaml").exists())

    def test_a_borderline_new_case_earns_more_runs_before_the_verdict(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_NEW_DELTA": "0.05,0.5"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "accepted", rec["why"])
        self.assertEqual(len(rec["escalated"]), 1)

    def test_a_flaky_regression_is_rechecked_and_a_real_one_still_rejects(self):
        for seq, verdict in (("0.6,0.95", "accepted"), ("0.6,0.6", "rejected")):
            d = make_repo()
            ev = evolve.Evolution(d)
            ev.harvest()
            with mock.patch.dict(os.environ, {"FAKE_OLD_SEQ": seq, "FAKE_COUNTER": tempfile.mkdtemp()}):
                [rec] = ev.learn(limit=1, apply=True)
            self.assertEqual(rec["verdict"], verdict, (seq, rec["why"]))
            self.assertEqual(rec["escalated"], ["old"])

    def test_a_lesson_that_bloats_the_skills_is_rejected_unmeasured(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, {"FAKE_AGENT": "bloat"}):
            [rec] = ev.learn(limit=1, apply=True)
        self.assertEqual(rec["verdict"], "bloated")
        self.assertIsNone(rec["score"])

    def learn_once(self, d, **env):
        ev = evolve.Evolution(d)
        ev.harvest()
        with mock.patch.dict(os.environ, env):
            [rec] = ev.learn(limit=1, apply=True)
        return ev, rec

    def test_k_focused_lanes_are_integrated_into_one_measured_candidate(self):
        d = make_repo(explore={"k": 2, "focuses": ["Your angle: tool.", "Your angle: case."]})
        _, rec = self.learn_once(d)
        self.assertEqual(rec["verdict"], "accepted", rec["why"])
        self.assertEqual(rec["explored"], {"k": 2, "valid": 2, "first_problem": None})
        self.assertEqual(rec["summary"], "Integrated lesson")
        self.assertEqual(list((d / "evals").glob("lesson-*/merged"))[0].read_text(), "2")

    def test_a_lane_that_breaks_the_gates_is_dropped_and_the_other_kept_as_is(self):
        d = make_repo(explore={"k": 2, "focuses": ["Your angle: tool.", "Your angle: case."]})
        _, rec = self.learn_once(d, FAKE_LANE_tool="break")
        self.assertEqual(rec["verdict"], "accepted", rec["why"])
        self.assertEqual(rec["explored"]["valid"], 1)
        self.assertTrue(list((d / "evals").glob("lesson-*/lane-case")))
        self.assertFalse((d / "BROKEN").exists())

    def test_when_every_lane_fails_the_first_failure_is_the_verdict(self):
        d = make_repo(explore={"k": 2, "focuses": ["Your angle: tool.", "Your angle: case."]})
        _, rec = self.learn_once(d, FAKE_AGENT="break")
        self.assertEqual(rec["verdict"], "failed-gates")

    def test_a_close_miss_is_archived_and_the_next_attempt_can_build_on_it(self):
        d = make_repo()
        ev, rec = self.learn_once(d, FAKE_NEW_DELTA="0.05")
        self.assertEqual(rec["verdict"], "rejected")
        self.assertTrue(rec["archived"].startswith("evolve/archive/"))
        self.assertIn(rec["archived"], ev.parents(rec["key"]))
        seen = d.parent / f"{d.name}-seen2"
        with mock.patch.object(ev.rng, "betavariate", lambda a, b: a / (a + b)):
            self.assertEqual(ev.pick_parent(rec["key"]), rec["archived"])
            with mock.patch.dict(os.environ, {"FAKE_SEEN": str(seen)}):
                [again] = ev.learn(limit=1, apply=True)
        self.assertEqual(again["parent"], rec["archived"])
        self.assertIn("lesson-", seen.read_text(), "the second attempt started from the first one's files")
        self.assertEqual(again["verdict"], "accepted", again["why"])

    def test_a_clear_miss_is_not_archived(self):
        d = make_repo()
        _, rec = self.learn_once(d, FAKE_NEW_DELTA="0")
        self.assertIsNone(rec["archived"])

    def test_a_description_that_crowds_another_skill_is_rejected_unmeasured(self):
        d = make_repo(rule={"max_description_overlap": 0.5})
        _, rec = self.learn_once(d, FAKE_AGENT="crowd")
        self.assertEqual(rec["verdict"], "crowds-routing")
        self.assertIsNone(rec["score"])

    def test_a_skill_that_stops_firing_on_its_own_case_is_rejected_after_a_recheck(self):
        d = make_repo()
        _, rec = self.learn_once(d, FAKE_FIRED_SEQ="0,0")
        self.assertEqual(rec["verdict"], "rejected")
        self.assertIn("routing", rec["why"])
        self.assertEqual(rec["escalated"], ["old"])
        d = make_repo()
        _, rec = self.learn_once(d, FAKE_FIRED_SEQ="0,1", FAKE_COUNTER=tempfile.mkdtemp())
        self.assertEqual(rec["verdict"], "accepted", rec["why"])

    def test_the_auditor_can_veto_a_lesson_before_its_eval_and_cannot_commit(self):
        d = make_repo(auditor_cmd=[sys.executable, str(FAKES / "evolve_agent.py"), "{brief}"])
        _, rec = self.learn_once(d, FAKE_AUDIT="FAIL")
        self.assertEqual(rec["verdict"], "audit-failed")
        self.assertIn("checks wording", rec["why"])
        self.assertIsNone(rec["merged"])
        self.assertIsNone(rec["score"], "the auditor runs before the eval, so a veto costs no eval")
        d = make_repo(auditor_cmd=[sys.executable, str(FAKES / "evolve_agent.py"), "{brief}"])
        _, rec = self.learn_once(d)
        self.assertEqual(rec["verdict"], "accepted")
        log = subprocess.run(["git", "log", "--format=%s"], cwd=d, text=True, capture_output=True).stdout
        self.assertNotIn("auditor sneaked", log)

    def test_a_case_a_lazy_run_could_pass_is_refused_before_any_eval(self):
        d = make_repo(rule={"min_strong_graders": 1})
        _, rec = self.learn_once(d, FAKE_AGENT="hollow")
        self.assertEqual(rec["verdict"], "hollow-case")
        for reason in ("only checks that a tool was called", "untouched scaffold", "emptied or created empty"):
            self.assertIn(reason, rec["why"])
        self.assertIsNone(rec["score"], "refused before the eval spent anything")
        d = make_repo(rule={"min_strong_graders": 1})
        _, rec = self.learn_once(d, FAKE_AGENT="forged")
        self.assertEqual(rec["verdict"], "hollow-case")
        self.assertIn("reads a file the run writes itself", rec["why"])
        d = make_repo(rule={"min_strong_graders": 1})
        _, rec = self.learn_once(d, FAKE_AGENT="names")
        self.assertEqual(rec["verdict"], "names-the-case")
        self.assertIn("app/clock.py", rec["why"])
        d = make_repo(rule={"min_strong_graders": 1})
        _, rec = self.learn_once(d, FAKE_AGENT="solid")
        self.assertEqual(rec["verdict"], "accepted", rec["why"])

    def test_the_gain_of_a_new_case_counts_outcome_graders_not_tool_calls(self):
        d = make_repo()
        _, rec = self.learn_once(d, FAKE_OUTCOME="0.67,0.67")
        self.assertEqual(rec["verdict"], "rejected")
        self.assertIn("on outcome graders", rec["why"])
        d = make_repo()
        _, rec = self.learn_once(d, FAKE_OUTCOME="1,0.33")
        self.assertEqual(rec["verdict"], "accepted", rec["why"])

    def test_the_next_attempt_reads_why_the_auditor_vetoed_and_a_closed_lesson_can_be_reopened(self):
        d = make_repo(auditor_cmd=[sys.executable, str(FAKES / "evolve_agent.py"), "{brief}"])
        ev, rec = self.learn_once(d, FAKE_AUDIT="FAIL")
        self.assertEqual(rec["verdict"], "audit-failed")
        seen = d.parent / f"{d.name}-brief"
        with mock.patch.dict(os.environ, {"FAKE_BRIEF": str(seen), "FAKE_AUDIT": "FAIL"}):
            ev.learn(limit=1, apply=True)
        self.assertIn("An independent auditor vetoed the last attempt:\nThe eval case checks wording", seen.read_text())
        self.assertEqual(ev.lessons(), [])
        ev.reopen(rec["key"], "the loop now refuses hollow cases")
        [lesson] = ev.lessons()
        self.assertEqual(lesson["key"], rec["key"])
        self.assertIn("reopened", ev.report())

    def test_retention_flags_a_case_a_later_change_unlearned(self):
        d = make_repo()
        ev, rec = self.learn_once(d)
        new = rec["new_cases"][0]
        ev.record({"kind": "prune", "key": "skill:alpha", "verdict": "rejected", "base_cases": {"old": 0.9, "sealed": 0.9, new: 0.4}})
        rows = {k["case"]: k for k in ev.retention()}
        self.assertEqual(rows[new]["from"], "Check money math with Decimal")
        self.assertTrue(rows[new]["forgotten"])
        self.assertFalse(rows["old"]["forgotten"])
        self.assertIn("**forgotten**", ev.report())

    def test_meta_proposes_a_valid_challenger_and_refuses_a_broken_one(self):
        d = make_repo()
        ev, _ = self.learn_once(d)
        with mock.patch.dict(os.environ, {"FAKE_META": "bad"}):
            rec = ev.meta()
        self.assertEqual(rec["verdict"], "rejected")
        self.assertIn("dropped placeholders", rec["why"])
        ev.teach("another lesson")
        ev.learn(limit=1, apply=True)
        rec = ev.meta()
        self.assertEqual(rec["verdict"], "challenger", rec["why"])
        self.assertIn(rec["brief"], ev.brief_variants())
        self.assertIsNone(ev.meta(), "only one challenger runs at a time")

    def test_a_challenger_brief_that_wins_its_trials_is_promoted(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        (d / "evolution" / "briefs").mkdir()
        (d / "evolution" / "briefs" / "brief-x.md").write_text("better {count} {evidence} {history} {slug} {gates} {minutes} {eval_cmd}")
        for verdict, brief in [("accepted", "briefs/brief-x.md")] * 4 + [("rejected", "brief.md")] * 4:
            ev.record({"kind": "lesson", "key": "k", "verdict": verdict, "brief": brief})
        [rec] = ev.settle_briefs()
        self.assertEqual(rec["verdict"], "promoted")
        self.assertTrue((d / "harness" / "evolve" / "brief.md").read_text().startswith("better"))
        self.assertEqual(list(ev.brief_variants()), ["brief.md"])
        self.assertNotEqual((ROOT / "harness" / "evolve" / "brief.md").read_text()[:6], "better")

    def test_pruning_keeps_a_skill_the_evals_need_and_retires_one_they_do_not(self):
        d = make_repo()
        ev = evolve.Evolution(d)
        with mock.patch.dict(os.environ, {"FAKE_NEEDS_SKILL": "alpha"}):
            kept = ev.prune(apply=True)
            self.assertEqual((kept["key"], kept["verdict"]), ("skill:alpha", "rejected"))
            self.assertTrue((d / "skills" / "alpha").exists())
            gone = ev.prune(apply=True)
        self.assertEqual((gone["key"], gone["verdict"]), ("skill:beta", "accepted"))
        self.assertFalse((d / "skills" / "beta").exists())

    def test_spending_stops_at_the_budget(self):
        d = make_repo(budget=0.5)
        ev = evolve.Evolution(d)
        ev.harvest()
        ev.learn(limit=1, apply=True)
        self.assertTrue(ev.over_budget())
        self.assertIsNone(ev.prune(apply=True))

    def test_report_lists_every_attempt(self):
        d = make_repo()
        self.assertEqual(evolve.main(["--root", str(d), "cycle", "--apply"]), 0)
        report = (d / "evolution" / "LEDGER.md").read_text()
        self.assertIn("| lesson |", report)
        self.assertIn("| prune |", report)
        self.assertIn("| meta |", report)
        self.assertIn("3 attempts", report)


if __name__ == "__main__":
    unittest.main()
