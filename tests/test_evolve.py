import json
import os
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


def make_repo(budget=100):
    d = Path(tempfile.mkdtemp())
    for skill in ("alpha", "beta"):
        (d / "skills" / skill).mkdir(parents=True)
        (d / "skills" / skill / "SKILL.md").write_text(f"---\nname: {skill}\n---\n")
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
        "protected": {"always": ["evolution/*", "harness/evolve.py"], "existing": ["tests/*"]}}))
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
        self.assertIn("2 attempts", report)


if __name__ == "__main__":
    unittest.main()
