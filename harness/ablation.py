#!/usr/bin/env python3
"""Blinded ablation eval for agent-facing text (step 3 of /prose-to-code).

Answers one question with data: does this AGENTS.md / skill / rule text make
the agent's work better, worse, or no different?

    python3 harness/ablation.py init  > ablation.json   # starter config
    python3 harness/ablation.py run    ablation.json     # condition x task x replicate
    python3 harness/ablation.py grade  ablation.json     # blinded judge pass
    python3 harness/ablation.py report ablation.json     # scorecard + prune verdicts

Design (from the 2026-12-03 prompt):
- every run is a fresh git worktree on a clean commit that differs ONLY in the text under test
- the prune rule is written in the config before anything runs
- probe tests live outside the repo and are copied in after the agent finishes
- the judge sees a diff with SHAs, branch names, paths and condition names stripped
- transcripts are audited for which text files were actually opened
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

STARTER = {
    "repo": ".",
    "base": "HEAD",
    "results_dir": ".ablation",
    "replicates": 3,
    "timeout_s": 1800,
    "agent_cmd": ["claude", "-p", "--output-format", "stream-json", "--verbose",
                  "--permission-mode", "acceptEdits", "--allowedTools", "Bash", "--", "{prompt}"],
    "judge_cmd": ["claude", "-p", "--model", "opus", "{prompt}"],
    "conditions": {
        "A": {"note": "full current instructions and skills", "remove": [], "write": {}},
        "B": {"note": "domain-only instructions", "remove": [".claude/skills/**", ".cursor/rules/**"], "write": {}},
        "C": {"note": "minimal root instructions only", "remove": [".claude/skills/**", ".cursor/rules/**", "docs/**/*.md", "**/AGENTS.md"],
              "write": {"CLAUDE.md": "Run the test suite before you finish.\n"}},
    },
    "tasks": [
        {"id": "task-1", "prompt": "Describe a real task from this repo's history here.",
         "probe_dir": "../ablation-probes/task-1", "probe_cmd": "python3 -m pytest -q probes",
         "rubric": "10 = correct, minimal, idiomatic for this codebase, root cause fixed; 0 = wrong or broken."}
    ],
    "prune_rule": {"margin": 2.0, "description": "Drop the larger text set unless its median judge score beats the smaller set by at least `margin` points and its probe pass rate is not lower."},
}

TEXT_GLOBS = ["**/AGENTS.md", "AGENTS.md", "**/CLAUDE.md", "CLAUDE.md", ".cursor/rules/**", ".claude/**", "**/SKILL.md", "docs/**/*.md"]
NEUTRAL_MSG = "snapshot"


def sh(cmd, cwd=None, check=True, timeout=None, **kw):
    return subprocess.run(cmd, cwd=cwd, check=check, timeout=timeout, text=True, capture_output=True, **kw)


def globmatch(path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-3] + "/")
    if pattern.startswith("**/"):
        return fnmatch.fnmatch(path, pattern[3:]) or fnmatch.fnmatch(path, "*/" + pattern[3:])
    return fnmatch.fnmatch(path, pattern)


def load(path: str) -> tuple[dict, Path, Path]:
    cfg = json.loads(Path(path).read_text())
    base_dir = Path(path).resolve().parent
    repo = (base_dir / cfg.get("repo", ".")).resolve()
    out = (base_dir / cfg.get("results_dir", ".ablation")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg["_base_dir"] = str(base_dir)
    return cfg, repo, out


def fill(cmd: list[str], **values) -> list[str]:
    return [part.format(**values) if "{" in part else part for part in cmd]


def run_usage(transcript: str) -> dict:
    usage = {}
    for line in transcript.splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            usage = {k: event[k] for k in ("total_cost_usd", "num_turns") if isinstance(event.get(k), (int, float))}
    return usage


def head(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[{len(text) - limit} later characters cut; judge only what is shown]"


def tracked_files(cwd: Path) -> list[str]:
    return sh(["git", "ls-files"], cwd=cwd).stdout.splitlines()


def prepare(repo: Path, base: str, cond: dict, workdir: Path) -> str:
    sh(["git", "worktree", "add", "--detach", str(workdir), base], cwd=repo)
    for f in tracked_files(workdir):
        if any(globmatch(f, p) for p in cond.get("remove", [])):
            sh(["git", "rm", "-q", "--cached", f], cwd=workdir)
            (workdir / f).unlink(missing_ok=True)
    for rel, content in cond.get("write", {}).items():
        target = workdir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        sh(["git", "add", rel], cwd=workdir)
    env = {"GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x@x", "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x@x",
           "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z"}
    sh(["git", "commit", "-q", "--allow-empty", "--no-verify", "-m", NEUTRAL_MSG], cwd=workdir, env={**os.environ, **env})
    return sh(["git", "rev-parse", "HEAD"], cwd=workdir).stdout.strip()


def opened_files(transcript: str, candidates: list[str]) -> dict[str, int]:
    hits = {}
    for c in candidates:
        n = len(re.findall(re.escape(c), transcript))
        if n:
            hits[c] = n
    return hits


def cmd_run(args) -> int:
    cfg, repo, out = load(args.config)
    runs_path = out / "runs.jsonl"
    done = {(r["task"], r["condition"], r["rep"]) for r in read_jsonl(runs_path)}
    text_files = [f for f in tracked_files(repo) if any(globmatch(f, p) for p in TEXT_GLOBS)]
    plan = [(t, c, rep) for t in cfg["tasks"] for c in cfg["conditions"] for rep in range(cfg.get("replicates", 3))]
    random.Random(args.seed).shuffle(plan)
    for task, cname, rep in plan:
        if (task["id"], cname, rep) in done:
            continue
        blind = f"{random.getrandbits(32):08x}"
        rundir = out / "runs" / blind
        rundir.mkdir(parents=True)
        workdir = Path(tempfile.mkdtemp(prefix="wt-")) / "repo"
        started = time.time()
        try:
            base_sha = prepare(repo, cfg.get("base", "HEAD"), cfg["conditions"][cname], workdir)
            agent = fill(cfg["conditions"][cname].get("agent_cmd", cfg["agent_cmd"]), prompt=task["prompt"])
            try:
                res = sh(agent, cwd=workdir, check=False, timeout=cfg.get("timeout_s", 1800))
                transcript, agent_rc = res.stdout + res.stderr, res.returncode
            except subprocess.TimeoutExpired as e:
                transcript, agent_rc = (e.stdout or "") if isinstance(e.stdout, str) else "", "timeout"
            (rundir / "transcript.txt").write_text(transcript)
            sh(["git", "add", "-A"], cwd=workdir)
            diff = sh(["git", "diff", "--cached", base_sha], cwd=workdir).stdout
            (rundir / "diff.patch").write_text(diff)
            probe = {"ran": False}
            if task.get("probe_dir"):
                src = (Path(cfg["_base_dir"]) / task["probe_dir"]).resolve()
                if src.is_dir():
                    shutil.copytree(src, workdir / "probes", dirs_exist_ok=True)
                    pr = sh(["bash", "-lc", task["probe_cmd"]], cwd=workdir, check=False, timeout=cfg.get("timeout_s", 1800))
                    probe = {"ran": True, "passed": pr.returncode == 0, "tail": (pr.stdout + pr.stderr)[-2000:]}
            rec = {"blind": blind, "task": task["id"], "condition": cname, "rep": rep, "agent_rc": agent_rc,
                   "seconds": round(time.time() - started, 1), "diff_lines": diff.count("\n"), "probe": probe,
                   "opened": opened_files(transcript, text_files), **run_usage(transcript)}
            append_jsonl(runs_path, rec)
            print(f"{task['id']} {cname} rep{rep} -> {blind} probe={probe.get('passed')}", file=sys.stderr)
        finally:
            sh(["git", "worktree", "remove", "--force", str(workdir)], cwd=repo, check=False)
            shutil.rmtree(workdir.parent, ignore_errors=True)
    return 0


def blind_diff(diff: str, condition_names: list[str]) -> str:
    diff = re.sub(r"\b[0-9a-f]{7,40}\b", "<sha>", diff)
    diff = re.sub(r"index \S+\.\.\S+", "index <sha>", diff)
    diff = re.sub(r"/(tmp|var|private)/\S*wt-\S+?/repo/", "", diff)
    for name in condition_names:
        if len(name) > 2:
            diff = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", "<cond>", diff)
    return diff


def parse_score(text: str) -> float | None:
    m = re.findall(r"SCORE\s*[:=]\s*(\d+(?:\.\d+)?)", text)
    return float(m[-1]) if m else None


def cmd_grade(args) -> int:
    cfg, _repo, out = load(args.config)
    tasks = {t["id"]: t for t in cfg["tasks"]}
    graded = {g["blind"] for g in read_jsonl(out / "grades.jsonl")}
    runs = [r for r in read_jsonl(out / "runs.jsonl") if r["blind"] not in graded]
    random.Random(args.seed).shuffle(runs)
    for r in runs:
        diff = blind_diff((out / "runs" / r["blind"] / "diff.patch").read_text(), list(cfg["conditions"]))
        task = tasks[r["task"]]
        prompt = (f"You are reviewing a code change made for this request:\n\n{task['prompt']}\n\n"
                  f"Rubric:\n{task['rubric']}\n\nProbe result (hidden behaviour tests): "
                  f"{'passed' if r['probe'].get('passed') else 'failed' if r['probe'].get('ran') else 'not run'}\n\n"
                  f"Judge only the diff below. End your reply with a line `SCORE: <0-10>`.\n\n```diff\n{head(diff, 120000)}\n```")
        res = sh(fill(cfg["judge_cmd"], prompt=prompt), cwd=out, check=False, timeout=cfg.get("timeout_s", 1800))
        score = parse_score(res.stdout)
        append_jsonl(out / "grades.jsonl", {"blind": r["blind"], "score": score, "judge_tail": res.stdout[-1500:]})
        print(f"{r['blind']} -> {score}", file=sys.stderr)
    return 0


def summarize(cfg: dict, runs: list[dict], grades: dict[str, float | None]) -> dict:
    by_cond = {}
    for cname in cfg["conditions"]:
        rs = [r for r in runs if r["condition"] == cname]
        scores = [grades[r["blind"]] for r in rs if grades.get(r["blind"]) is not None]
        probes = [r["probe"]["passed"] for r in rs if r["probe"].get("ran")]
        by_cond[cname] = {
            "runs": len(rs),
            "median_score": statistics.median(scores) if scores else None,
            "probe_pass_rate": (sum(probes) / len(probes)) if probes else None,
            "median_diff_lines": statistics.median([r["diff_lines"] for r in rs]) if rs else None,
            "cost_usd": round(sum(r.get("total_cost_usd", 0) for r in rs), 4),
            "opened": sorted({f for r in rs for f in r.get("opened", {})}),
        }
    return by_cond


def verdicts(cfg: dict, summary: dict) -> list[str]:
    margin = cfg.get("prune_rule", {}).get("margin", 2.0)
    names = list(cfg["conditions"])
    lines = []
    for larger, smaller in zip(names, names[1:], strict=False):
        a, b = summary[larger], summary[smaller]
        if a["median_score"] is None or b["median_score"] is None:
            lines.append(f"{larger} vs {smaller}: not enough graded runs")
            continue
        lead = a["median_score"] - b["median_score"]
        probe_ok = (a["probe_pass_rate"] or 0) >= (b["probe_pass_rate"] or 0)
        keep = lead >= margin and probe_ok
        lines.append(f"{larger} vs {smaller}: median lead {lead:+.1f} (need >= {margin}), probes {'ok' if probe_ok else 'regressed'} -> "
                     + ("KEEP the extra text in " + larger if keep else "PRUNE the text " + larger + " adds over " + smaller))
    return lines


def cmd_report(args) -> int:
    cfg, repo, out = load(args.config)
    runs = read_jsonl(out / "runs.jsonl")
    grades = {g["blind"]: g["score"] for g in read_jsonl(out / "grades.jsonl")}
    summary = summarize(cfg, runs, grades)
    text_files = [f for f in tracked_files(repo) if any(globmatch(f, p) for p in TEXT_GLOBS)]
    ever_opened = {f for s in summary.values() for f in s["opened"]}
    lines = ["# Ablation scorecard", "", f"Prune rule (pre-registered): {cfg.get('prune_rule', {}).get('description', '')}", "",
             "| condition | runs | median score | probe pass | median diff lines | agent cost |", "|---|---:|---:|---:|---:|---:|"]
    for c, s in summary.items():
        pr = "-" if s["probe_pass_rate"] is None else f"{s['probe_pass_rate']:.0%}"
        lines.append(f"| {c} ({cfg['conditions'][c].get('note', '')}) | {s['runs']} | {s['median_score']} | {pr} | {s['median_diff_lines']} | ${s['cost_usd']:.2f} |")
    lines += ["", "## Verdicts"] + [f"- {v}" for v in verdicts(cfg, summary)]
    lines += ["", "## Agent text never opened in any run"] + [f"- {f}" for f in text_files if f not in ever_opened]
    print("\n".join(lines))
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2))
    return 0


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def append_jsonl(path: Path, rec: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    for name in ("run", "grade", "report"):
        p = sub.add_parser(name)
        p.add_argument("config")
        p.add_argument("--seed", type=int, default=None)
        if name == "report":
            p.add_argument("--json", help="also write the summary as JSON to this path")
    args = ap.parse_args(argv)
    if args.cmd == "init":
        print(json.dumps(STARTER, indent=2))
        return 0
    return {"run": cmd_run, "grade": cmd_grade, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
