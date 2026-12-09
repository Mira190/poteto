import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKES = ROOT / "tests" / "fakes"
sys.path.insert(0, str(ROOT / "harness"))

import ablation  # noqa: E402
import check_skills  # noqa: E402
import comment_ratchet  # noqa: E402
import delta  # noqa: E402
import kitchen  # noqa: E402
import ladder  # noqa: E402
import prose_inventory  # noqa: E402
import prove_check  # noqa: E402


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True).stdout


def make_repo(files: dict[str, str]) -> Path:
    d = Path(tempfile.mkdtemp()) / "repo"
    d.mkdir()
    for rel, content in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(content)
    git("init", "-q", "-b", "main", cwd=d)
    git("add", "-A", cwd=d)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init", cwd=d)
    return d


class SkillsGate(unittest.TestCase):
    def test_repo_skills_pass_their_own_checks(self):
        self.assertEqual(check_skills.check(ROOT), [])

    def test_long_skill_fails(self):
        d = make_repo({"skills/x/SKILL.md": "---\nname: x\ndescription: d\n---\n" + "line\n" * 200})
        self.assertTrue(any("max" in e for e in check_skills.check(d)))


class Ladder(unittest.TestCase):
    def test_finds_evidence_and_gaps(self):
        d = make_repo({
            "package.json": json.dumps({"devDependencies": {"eslint": "9", "fast-check": "3"}}),
            "tsconfig.json": '{"compilerOptions": {"strict": true}}',
            "src/a.test.ts": "test()",
            ".github/workflows/ci.yml": "on: push",
        })
        found = {r.name: r.found for r in ladder.scan(d)}
        self.assertTrue(found["strict types"])
        self.assertTrue(found["linter"])
        self.assertTrue(found["property-based / fuzzing"])
        self.assertTrue(found["CI gates"])
        self.assertFalse(found["model checking / proofs / SMT"])


class Prose(unittest.TestCase):
    def test_buckets(self):
        d = make_repo({"AGENTS.md": "# Rules\n\n- Never use moment, use date-fns instead\n- `src/db.ts` holds the pool\n- Think about the user first when naming things\n",
                       "src/db.ts": "x"})
        rows = prose_inventory.inventory(d)
        buckets = [c["bucket"] for c in rows[0]["claims"]]
        self.assertEqual(buckets, ["enforceable", "restates-code", "judgment"])


class Ratchet(unittest.TestCase):
    def test_counts_and_ratchets(self):
        self.assertEqual(comment_ratchet.count_comments("a = 1  \n# hi\n# KEEP: safari bug\n", "#"), 1)
        self.assertEqual(comment_ratchet.count_comments("/* a\n b */\nx // no\n// yes\n", "//"), 3)
        d = make_repo({"a.py": "# one\nx = 1\n"})
        self.assertEqual(comment_ratchet.main(["update", str(d)]), 0)
        self.assertEqual(comment_ratchet.main(["check", str(d)]), 0)
        (d / "a.py").write_text("# one\n# two\nx = 1\n")
        git("add", "-A", cwd=d)
        self.assertEqual(comment_ratchet.main(["check", str(d)]), 1)
        (d / ".comment-ratchet-ignore").write_text("a.py\n")
        self.assertEqual(comment_ratchet.main(["check", str(d)]), 0)


def kitchen_repo(gate: str) -> tuple[Path, kitchen.Kitchen]:
    d = make_repo({"README.md": "x\n", "kitchen/tickets/t1.md": "# add feature\n## Done when\n- feature.txt says ok\n## Evidence\n- cat feature.txt\n"})
    cfg = {"gates": [gate], "worker_cmd": [sys.executable, str(FAKES / "worker.py"), "{brief}"],
           "verifier_cmd": [sys.executable, str(FAKES / "verifier.py"), "{brief}"], "max_attempts": 2, "parallel": 1}
    return d, kitchen.Kitchen(d, cfg)


class KitchenLine(unittest.TestCase):
    def setUp(self):
        import os
        self.env = dict(os.environ)

    def tearDown(self):
        import os
        os.environ.clear()
        os.environ.update(self.env)

    def test_happy_path_ready_on_first_try(self):
        import os
        os.environ["FAKE_WORKER"] = "good"
        d, k = kitchen_repo("grep -qx ok feature.txt")
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")
        self.assertIn("ok", git("show", "kitchen/t1:feature.txt", cwd=d))
        self.assertEqual(k.latest()["t1"]["result"], "READY")
        self.assertEqual(git("worktree", "list", cwd=d).count("\n"), 1)

    def test_gate_failure_feeds_back_and_retries(self):
        import os
        os.environ["FAKE_WORKER"] = "fix-on-retry"
        d, k = kitchen_repo("grep -qx ok feature.txt")
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")
        stages = [(r["attempt"], r["stage"], r["result"]) for r in k.rows()]
        self.assertIn(("1", "gates", "FAIL"), stages)
        self.assertIn(("2", "ticket", "READY"), stages)

    def test_untracked_gate_output_is_not_tampering(self):
        import os
        os.environ["FAKE_WORKER"] = "good"
        d, k = kitchen_repo("touch gate-cache.tmp")
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")

    def test_verifier_fail_ends_stuck(self):
        import os
        os.environ["FAKE_WORKER"] = "good"
        os.environ["FAKE_VERDICT"] = "FAIL"
        d, k = kitchen_repo("true")
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "STUCK")

    def test_json_output_records_spend_and_reads_verdict(self):
        import io
        import os
        from contextlib import redirect_stdout
        os.environ.update(FAKE_WORKER="good", FAKE_JSON="1")
        d, k = kitchen_repo("true")
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")
        details = " ".join(r["detail"] for r in k.rows())
        self.assertIn("cost=$0.2500 turns=4", details)
        buf = io.StringIO()
        with redirect_stdout(buf):
            kitchen.main(["--root", str(d), "stats"])
        self.assertIn("$0.35 per ready ticket", buf.getvalue())

    def test_missing_verdict_is_not_reported_as_a_rejection(self):
        import os
        d, k = kitchen_repo("true")
        log = d / ".kitchen/briefs.txt"
        os.environ.update(FAKE_WORKER="good", FAKE_VERDICT="NONE", FAKE_VERDICT_ONCE=str(d / ".kitchen/once"),
                          FAKE_BRIEF_LOG=str(log))
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")
        self.assertIn(("1", "verifier", "NO_VERDICT"), [(r["attempt"], r["stage"], r["result"]) for r in k.rows()])
        second = log.read_text().split("=====")[1]
        self.assertIn("ended without a verdict", second)
        self.assertNotIn("rejected", second)

    def test_timeout_is_logged_and_told_to_the_next_attempt(self):
        import os
        d, k = kitchen_repo("true")
        k.cfg["timeout_s"] = 2
        log = d / ".kitchen/briefs.txt"
        os.environ.update(FAKE_WORKER="hang", FAKE_BRIEF_LOG=str(log))
        self.assertEqual(k.cook("t1", d / "kitchen/tickets/t1.md"), "PASS")
        self.assertIn(("1", "worker", "TIMEOUT"), [(r["attempt"], r["stage"], r["result"]) for r in k.rows()])
        self.assertIn("stopped at the 1-minute limit", log.read_text().split("=====")[1])

    def test_default_commands_end_options_before_the_brief(self):
        for key in ("worker_cmd", "verifier_cmd"):
            cmd = kitchen.DEFAULT_CONFIG[key]
            self.assertEqual(cmd[-2:], ["--", "{brief}"], key)
            self.assertIn("Bash", cmd[cmd.index("--allowedTools") + 1], key)

    def test_truncated_feedback_says_so(self):
        self.assertEqual(kitchen.tail("abc", 5), "abc")
        self.assertTrue(kitchen.tail("x" * 10, 4).startswith("[6 earlier characters cut]"))

    def test_corrections_ledger(self):
        d, _ = kitchen_repo("true")
        self.assertEqual(kitchen.main(["--root", str(d), "correct", "agent wrapped fetch in try/except"]), 0)
        cid = (d / ".kitchen/corrections.tsv").read_text().splitlines()[1].split("\t")[0]
        self.assertEqual(kitchen.main(["--root", str(d), "encoded", cid, "lint: no-swallowed-errors"]), 0)
        self.assertIn("encoded", (d / ".kitchen/corrections.tsv").read_text())


class TicketLint(unittest.TestCase):
    def test_rejects_vague_ticket(self):
        self.assertEqual(kitchen.lint_ticket("# t\n## Done when\n- a\n## Evidence\n- b\n"), [])
        self.assertEqual(len(kitchen.lint_ticket("make it better")), 3)

    def test_invalid_ticket_never_reaches_a_worker(self):
        d, k = kitchen_repo("true")
        (d / "kitchen/tickets/t2.md").write_text("fix the thing\n")
        self.assertEqual(k.cook("t2", d / "kitchen/tickets/t2.md"), "INVALID")
        self.assertFalse((d / ".kitchen/runs/t2").exists())


def commit(d: Path, msg: str) -> str:
    git("add", "-A", cwd=d)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg, cwd=d)
    return git("rev-parse", "HEAD", cwd=d).strip()


class ProveCheck(unittest.TestCase):
    def setUp(self):
        self.d = make_repo({"calc.py": "def add(a, b):\n    return a - b\n"})
        (self.d / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        self.fix = commit(self.d, "fix: add")
        (self.d / "check_add.py").write_text("from calc import add\nassert add(2, 2) == 4, 'add must sum; see calc.add'\n")
        commit(self.d, "test: guard add")

    def test_real_check_is_proven(self):
        ok, _ = prove_check.prove(self.d, "python3 check_add.py", self.fix, ["calc.py"], None, r"must sum", 60)
        self.assertTrue(ok)

    def test_vacuous_check_is_not_proven(self):
        ok, lines = prove_check.prove(self.d, "true", self.fix, ["calc.py"], None, None, 60)
        self.assertFalse(ok)
        self.assertIn("PASSES", "\n".join(lines))

    def test_uncommitted_check_and_injected_violation(self):
        (self.d / "no_print.py").write_text("import pathlib, sys\nsys.exit('print' in pathlib.Path('calc.py').read_text())\n")
        ok, lines = prove_check.prove(self.d, "python3 no_print.py", None, [], None, None, 60, ["calc.py::print('x')"])
        self.assertTrue(ok, lines)

    def test_read_only_git_falls_back_to_copies(self):
        from unittest import mock
        (self.d / "no_print.py").write_text("import pathlib, sys\nsys.exit('print' in pathlib.Path('calc.py').read_text())\n")
        denied = subprocess.CalledProcessError(128, "git", stderr="failed to insert into database")
        with mock.patch.object(prove_check, "snapshot", side_effect=denied):
            ok, lines = prove_check.prove(self.d, "python3 no_print.py", None, [], None, None, 60, ["calc.py::print('x')"])
            vacuous, _ = prove_check.prove(self.d, "true", None, [], None, None, 60, ["calc.py::print('x')"])
        self.assertTrue(ok, lines)
        self.assertIn("plain copies", "\n".join(lines))
        self.assertFalse(vacuous)
        self.assertNotIn("print", (self.d / "calc.py").read_text())

    def test_fallback_restores_a_fixed_file_on_the_copy(self):
        from unittest import mock
        denied = subprocess.CalledProcessError(128, "git", stderr="read-only")
        with mock.patch.object(prove_check, "snapshot", side_effect=denied):
            ok, lines = prove_check.prove(self.d, "python3 check_add.py", self.fix, ["calc.py"], None, r"must sum", 60)
        self.assertTrue(ok, lines)

    def test_unwritable_setup_explains_manual_proof(self):
        from unittest import mock
        denied = subprocess.CalledProcessError(128, "git", stderr="read-only")
        with mock.patch.object(prove_check, "snapshot", side_effect=denied), \
                mock.patch.object(prove_check, "copy_trees", side_effect=OSError("read-only file system")):
            with self.assertRaises(prove_check.SetupError) as ctx:
                prove_check.prove(self.d, "true", None, [], None, None, 10, ["x.py::y"])
        self.assertIn("by hand", str(ctx.exception))

    def test_failure_must_name_the_fix(self):
        ok, _ = prove_check.prove(self.d, "python3 check_add.py", self.fix, ["calc.py"], None, r"use db\.tx", 60)
        self.assertFalse(ok)


class Delta(unittest.TestCase):
    def test_counts_prose_and_comments(self):
        d = make_repo({"AGENTS.md": "x" * 100, "a.py": "# c\n# d\nx = 1\n"})
        base = git("rev-parse", "HEAD", cwd=d).strip()
        (d / "AGENTS.md").write_text("x" * 10)
        (d / "a.py").write_text("x = 1\n")
        commit(d, "garden")
        a, b = delta.measure(base, d), delta.measure("HEAD", d)
        self.assertEqual((b["agent_text_bytes"] - a["agent_text_bytes"], b["comments"] - a["comments"]), (-90, -2))


class Ablation(unittest.TestCase):
    def test_usage_comes_from_the_stream_result_event(self):
        stream = '{"type":"assistant"}\nnot json\n{"type":"result","total_cost_usd":0.42,"num_turns":7}\n'
        self.assertEqual(ablation.run_usage(stream), {"total_cost_usd": 0.42, "num_turns": 7})
        self.assertEqual(ablation.run_usage("plain text"), {})

    def test_default_agent_cmd_allows_bash_and_ends_options(self):
        cmd = ablation.STARTER["agent_cmd"]
        self.assertEqual(cmd[-2:], ["--", "{prompt}"])
        self.assertIn("Bash", cmd[cmd.index("--allowedTools") + 1])

    def test_judge_sees_a_cut_marker(self):
        self.assertEqual(ablation.head("abc", 5), "abc")
        self.assertIn("[6 later characters cut", ablation.head("x" * 10, 4))

    def test_full_loop_prefers_text_that_helps(self):
        d = make_repo({"AGENTS.md": "Be careful.\n", "src/x.py": "x = 1\n"})
        probes = d.parent / "probes"
        probes.mkdir()
        (probes / "check.sh").write_text("grep -q careful answer.txt\n")
        cfg = {"repo": "repo", "results_dir": "out", "replicates": 2, "timeout_s": 60,
               "agent_cmd": [sys.executable, str(FAKES / "ablation_agent.py"), "{prompt}"],
               "judge_cmd": [sys.executable, str(FAKES / "judge.py"), "{prompt}"],
               "conditions": {"A": {"remove": []}, "C": {"remove": ["AGENTS.md"]}},
               "tasks": [{"id": "t", "prompt": "do it", "probe_dir": "probes", "probe_cmd": "bash probes/check.sh", "rubric": "r"}],
               "prune_rule": {"margin": 2}}
        path = d.parent / "ablation.json"
        path.write_text(json.dumps(cfg))
        self.assertEqual(ablation.main(["run", str(path), "--seed", "1"]), 0)
        self.assertEqual(ablation.main(["grade", str(path), "--seed", "1"]), 0)
        c, _, out = ablation.load(str(path))
        runs = ablation.read_jsonl(out / "runs.jsonl")
        grades = {g["blind"]: g["score"] for g in ablation.read_jsonl(out / "grades.jsonl")}
        summary = ablation.summarize(c, runs, grades)
        self.assertEqual(summary["A"]["median_score"], 9)
        self.assertEqual(summary["C"]["probe_pass_rate"], 0)
        self.assertIn("AGENTS.md", summary["A"]["opened"])
        self.assertIn("KEEP", ablation.verdicts(c, summary)[0])
        diff = (out / "runs" / runs[0]["blind"] / "diff.patch").read_text()
        self.assertNotIn("<cond>", diff)
        self.assertNotRegex(ablation.blind_diff("index abc1234..def5678 100644", ["A"]), r"abc1234")

    def test_blinding_replaces_whole_condition_names_only(self):
        diff = "+test('replay without data.ts', () => {})\n+// built with no-plugin\n"
        out = ablation.blind_diff(diff, ["with", "no-plugin", "plugin"])
        self.assertIn("replay without data.ts", out)
        self.assertIn("built <cond> <cond>", out)

    def test_a_condition_can_run_its_own_agent_command(self):
        d = make_repo({"src/x.py": "x = 1\n"})
        override = [sys.executable, "-c", "open('answer.txt', 'w').write('plugin arm\\n')"]
        cfg = {"repo": "repo", "results_dir": "out", "replicates": 1, "timeout_s": 60,
               "agent_cmd": [sys.executable, str(FAKES / "ablation_agent.py"), "{prompt}"],
               "conditions": {"with": {"remove": [], "agent_cmd": override}, "without": {"remove": []}},
               "tasks": [{"id": "t", "prompt": "do it", "rubric": "r"}]}
        path = d.parent / "ablation.json"
        path.write_text(json.dumps(cfg))
        self.assertEqual(ablation.main(["run", str(path), "--seed", "1"]), 0)
        _, _, out = ablation.load(str(path))
        diffs = {r["condition"]: (out / "runs" / r["blind"] / "diff.patch").read_text() for r in ablation.read_jsonl(out / "runs.jsonl")}
        self.assertIn("plugin arm", diffs["with"])
        self.assertIn("sloppy", diffs["without"])


if __name__ == "__main__":
    unittest.main()
