#!/usr/bin/env python3
"""Let the plugin learn from its own use, and keep only what the evals say helps.

    python3 harness/evolve.py harvest            # corrections, failed eval graders, `lesson` issues -> .evolution/inbox.jsonl
    python3 harness/evolve.py lessons            # clusters that recur often enough to act on
    python3 harness/evolve.py teach "..."        # a lesson typed by a person; counts once, like a `lesson` issue
    python3 harness/evolve.py learn --limit 2    # an agent teaches each lesson on a branch; the eval suite decides
    python3 harness/evolve.py prune              # try deleting the least recently tested skill; keep the deletion if nothing drops
    python3 harness/evolve.py cycle --apply      # all of the above under the budget, merging what passes
    python3 harness/evolve.py report             # evolution/LEDGER.md from evolution/ledger.jsonl

Rules live in evolution/config.json and are fixed before any run. Additions must win; deletions win ties.
Raw evidence stays in .evolution/ (git-ignored). The committed ledger holds only decisions and numbers.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kitchen import read_agent_output  # noqa: E402

BRIEFS = Path(__file__).resolve().parent / "evolve"
CORRECTION = re.compile(
    r"(?i)(^|\W)(no[,.!]|don'?t|do not|stop\b|wrong|again|instead|not what|why did you|you forgot|i said|never\b)"
    r"|不对|不要|别再|又|错了|不是这样|忘了|说过|为什么没")


def git(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=check)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def digest(*parts: str) -> str:
    return hashlib.sha1("\x00".join(parts).encode()).hexdigest()[:10]


def tokens(text: str) -> set[str]:
    words = {w for w in re.findall(r"[a-z][a-z_]{2,}", text.lower())}
    cjk = re.findall(r"[一-鿿]", text)
    return words | {a + b for a, b in zip(cjk, cjk[1:], strict=False)}


def similar(a: set[str], b: set[str], threshold: float = 0.35) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= threshold


def prose_bytes(root: Path) -> int:
    files = list((root / "skills").glob("**/*.md")) + list((root / "agents").glob("*.md"))
    return sum(f.stat().st_size for f in files if f.is_file())


class Evolution:
    def __init__(self, root: Path):
        self.root = root
        self.cfg = json.loads((root / "evolution" / "config.json").read_text())
        self.state = root / ".evolution"
        self.inbox = self.state / "inbox.jsonl"
        self.ledger_path = root / "evolution" / "ledger.jsonl"
        self.spent = 0.0
        self.unbilled = 0.0

    def ledger(self) -> list[dict]:
        return read_jsonl(self.ledger_path)

    def record(self, rec: dict) -> None:
        rows = self.ledger() + [{"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}]
        write_jsonl(self.ledger_path, rows)

    def over_budget(self) -> bool:
        return self.spent >= self.cfg.get("budget_usd", 10)

    def harvest(self) -> int:
        signals = {s["id"]: s for s in read_jsonl(self.inbox) if s["source"] != "eval"}
        before = len(signals)
        for s in self.from_transcripts() + self.from_evals() + self.from_issues():
            signals.setdefault(s["id"], s)
        write_jsonl(self.inbox, list(signals.values()))
        return len(signals) - before

    def from_transcripts(self) -> list[dict]:
        out = []
        for d in self.cfg["sources"].get("transcripts", []):
            for f in sorted(Path(os.path.expanduser(d)).glob("**/*.jsonl")):
                first = True
                for line in f.read_text(errors="ignore").splitlines():
                    try:
                        ev = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    msg = ev.get("message") or {}
                    text = msg.get("content")
                    if ev.get("type") != "user" or ev.get("isSidechain") or ev.get("isMeta") or not isinstance(text, str):
                        continue
                    text = text.strip()
                    if not text or text.startswith("<"):
                        continue
                    if first:
                        first = False
                        continue
                    if len(text) > 2000 or not CORRECTION.search(text):
                        continue
                    out.append({"id": digest("t", text), "source": "correction", "text": text, "ref": f.name})
        return out

    def from_evals(self) -> list[dict]:
        latest = {}
        for f in sorted((self.root / self.cfg["sources"].get("eval_results", "evals/results")).glob("*/aggregate-result.json")):
            for case in json.loads(f.read_text()).get("cases", []):
                latest[case["name"]] = (f, case)
        out = []
        for f, case in latest.values():
            for run in case.get("arms", {}).get("with", []):
                for g in run.get("graders", []):
                    if not g.get("passed") and g.get("scored", True):
                        text = f"eval case {case['name']}: grader {g['name']} failed with the plugin loaded. {g.get('explanation', '')[:300]}"
                        out.append({"id": digest("e", f.parent.name, case["name"], g["name"], run.get("startedAt", "")),
                                    "source": "eval", "key": f"eval:{case['name']}:{g['name']}", "text": text, "ref": f.parent.name})
        return out

    def from_issues(self) -> list[dict]:
        repo, label = self.cfg["sources"].get("github_repo"), self.cfg["sources"].get("github_label")
        if not repo or not label or not shutil.which("gh"):
            return []
        r = subprocess.run(["gh", "api", "-X", "GET", f"repos/{repo}/issues", "-f", f"labels={label}", "-f", "state=open"],
                           text=True, capture_output=True)
        if r.returncode != 0:
            print(f"github lessons skipped: {r.stderr.strip()[:200]}", file=sys.stderr)
            return []
        return [{"id": digest("i", str(i["number"])), "source": "issue", "key": f"issue:{i['number']}",
                 "text": f"{i['title']}\n{i.get('body') or ''}"[:2000], "ref": f"#{i['number']}"} for i in json.loads(r.stdout)]

    def teach(self, text: str) -> str:
        signal = {"id": digest("h", text), "source": "human", "key": f"human:{digest(text)}", "text": text, "ref": "teach"}
        rows = [s for s in read_jsonl(self.inbox) if s["id"] != signal["id"]] + [signal]
        write_jsonl(self.inbox, rows)
        return signal["key"]

    def lessons(self) -> list[dict]:
        clusters: list[dict] = []
        for s in read_jsonl(self.inbox):
            toks = tokens(s["text"])
            home = next((c for c in clusters if (s.get("key") and s.get("key") == c["key"])
                         or (not s.get("key") and not c["keyed"] and similar(toks, c["tokens"]))), None)
            if home is None:
                home = {"key": s.get("key") or f"lesson:{s['id']}", "keyed": bool(s.get("key")), "tokens": toks, "signals": []}
                clusters.append(home)
            home["signals"].append(s)
        done = {}
        for rec in self.ledger():
            if rec.get("kind") == "lesson":
                done.setdefault(rec["key"], []).append(rec["verdict"])
        need = self.cfg["rule"].get("min_recurrence", 2)
        ready = []
        for c in clusters:
            verdicts = done.get(c["key"], [])
            if "accepted" in verdicts or len(verdicts) >= self.cfg["rule"].get("max_attempts", 2):
                continue
            if len(c["signals"]) >= need or any(s["source"] in ("issue", "human") for s in c["signals"]):
                ready.append({"key": c["key"], "signals": c["signals"]})
        return sorted(ready, key=lambda c: -len(c["signals"]))

    def worktree(self, name: str) -> Path:
        wt = self.state / "wt" / name
        if wt.exists():
            self.drop(name)
        git("worktree", "add", "-q", "-b", f"evolve/{name}", str(wt), "HEAD", cwd=self.root)
        return wt

    def drop(self, name: str) -> None:
        git("worktree", "remove", "--force", str(self.state / "wt" / name), cwd=self.root, check=False)
        git("branch", "-D", f"evolve/{name}", cwd=self.root, check=False)

    def gates_pass(self, cwd: Path) -> tuple[bool, str]:
        r = subprocess.run(["bash", "-c", self.cfg["gates"]], cwd=cwd, text=True, capture_output=True,
                           timeout=self.cfg.get("gate_timeout_s", 900))
        return r.returncode == 0, (r.stdout + r.stderr)[-1500:]

    def measure(self, cwd: Path, case: str | None = None, runs: int | None = None) -> dict:
        started = time.time()
        cmd = [a.replace("{max_cost}", str(self.cfg.get("eval_max_cost_usd", 10))) for a in self.cfg["measure_cmd"]]
        cmd += ["--case", case] if case else []
        cmd += ["--runs", str(runs)] if runs else []
        subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, timeout=self.cfg.get("eval_timeout_s", 3600))
        found = [f for f in (cwd / "evals" / "results").glob("*/aggregate-result.json") if f.stat().st_mtime >= started - 1]
        if not found:
            return {"error": "the eval run wrote no aggregate-result.json"}
        a = json.loads(max(found, key=lambda f: f.stat().st_mtime).read_text())
        self.spent += a.get("costUsd") or 0
        return {"score": a["aggregates"]["overallScore"], "cost_usd": round(a.get("costUsd") or 0, 3),
                "cases": {c["name"]: {"score": c["aggregates"]["score"], "delta": c["aggregates"]["delta"],
                                      "runs": c.get("runsPerCase") or runs or 3} for c in a["cases"]}}

    def more_runs(self, cwd: Path, name: str, have: dict, bill: dict) -> dict:
        extra = self.measure(cwd, case=name, runs=self.cfg["rule"].get("escalate_runs", 6))
        bill["cost"] += extra.get("cost_usd") or 0
        got = extra.get("cases", {}).get(name)
        if not got:
            return have
        n = have["runs"] + got["runs"]
        return {"score": (have["score"] * have["runs"] + got["score"] * got["runs"]) / n,
                "delta": (have["delta"] * have["runs"] + got["delta"] * got["runs"]) / n, "runs": n}

    def baseline(self) -> dict:
        skip = self.cfg.get("not_measured", [])
        listing = [line for line in git("ls-tree", "-r", "HEAD", cwd=self.root).stdout.splitlines()
                   if not any(fnmatch.fnmatch(line.split("\t", 1)[1], g) for g in skip)]
        tree = hashlib.sha1("\n".join(listing).encode()).hexdigest()
        cache = self.state / "baselines.json"
        known = json.loads(cache.read_text()) if cache.exists() else {}
        if tree not in known:
            wt = self.worktree(f"baseline-{tree[:8]}")
            try:
                known[tree] = self.measure(wt)
                self.unbilled += known[tree].get("cost_usd") or 0
            finally:
                self.drop(f"baseline-{tree[:8]}")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(known, indent=2))
        return known[tree]

    def judge(self, base: dict, cand: dict, kind: str, wt: Path | None = None) -> tuple[str, str, dict]:
        rule = self.cfg["rule"]
        info: dict = {"escalated": [], "bill": {"cost": 0.0}}
        if "error" in cand or "error" in base:
            return "failed", cand.get("error") or base.get("error"), info
        tol = rule.get("regress_tolerance", 0.1)
        base_cases = {n: dict(c, runs=c.get("runs", 3)) for n, c in base["cases"].items()}
        cand_cases = {n: dict(c, runs=c.get("runs", 3)) for n, c in cand["cases"].items()}
        base_wt = None
        try:
            for name, b in base_cases.items():
                c = cand_cases.get(name)
                if c is None:
                    return "rejected", f"eval case {name} disappeared", info
                if c["score"] < b["score"] - tol and wt is not None:
                    info["escalated"].append(name)
                    if base_wt is None:
                        base_wt = self.worktree("recheck-base")
                    cand_cases[name] = c = self.more_runs(wt, name, c, info["bill"])
                    base_cases[name] = b = self.more_runs(base_wt, name, b, info["bill"])
                if c["score"] < b["score"] - tol:
                    return "rejected", f"{name} fell from {b['score']:.2f} to {c['score']:.2f} over {c['runs']} runs", info
            diffs = {n: cand_cases[n]["score"] - b["score"] for n, b in base_cases.items()}
            mean = sum(diffs.values()) / len(diffs) if diffs else 0.0
            info["mean_change"] = round(mean, 3)
            hidden = [n for n in diffs if n in self.cfg.get("holdout", [])]
            seen = [n for n in diffs if n not in hidden]
            if hidden and seen:
                info["holdout_gap"] = round(sum(diffs[n] for n in seen) / len(seen) - sum(diffs[n] for n in hidden) / len(hidden), 3)
            if mean < -rule.get("mean_regress_tolerance", 0.05):
                return "rejected", f"existing cases fell by {-mean:.2f} on average", info
            if kind == "prune":
                return "accepted", f"no eval case dropped beyond the tolerance (mean change {mean:+.2f})", info
            new = {n: c for n, c in cand_cases.items() if n not in base_cases}
            if not new:
                return "rejected", "no new eval case pins the lesson", info
            floor, gain = rule.get("new_case_min_score", 0.67), rule.get("new_case_min_delta", 0.1)
            for name, c in new.items():
                if (c["score"] < floor or c["delta"] < gain) and c["delta"] > 0 and wt is not None:
                    info["escalated"].append(name)
                    new[name] = c = self.more_runs(wt, name, c, info["bill"])
                if c["score"] < floor or c["delta"] < gain:
                    return "rejected", f"new case {name} scored {c['score']:.2f} with a gain of {c['delta']:+.2f} over no plugin", info
            return "accepted", f"new cases {', '.join(sorted(new))} pass and beat no plugin; nothing regressed", info
        finally:
            if base_wt is not None:
                self.drop("recheck-base")

    def finish(self, name: str, verdict: str, apply: bool, subject: str, head: str = "HEAD") -> str | None:
        if verdict != "accepted":
            wt = self.state / "wt" / name
            if wt.exists():
                patch = git("diff", head, "HEAD", cwd=wt, check=False).stdout
                if patch:
                    (self.state / "archive").mkdir(parents=True, exist_ok=True)
                    (self.state / "archive" / f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.patch").write_text(patch)
            self.drop(name)
            return None
        git("worktree", "remove", "--force", str(self.state / "wt" / name), cwd=self.root, check=False)
        if not apply:
            return None
        git("merge", "--no-ff", "-q", "-m", f"evolve: {subject}", f"evolve/{name}", cwd=self.root)
        git("branch", "-D", f"evolve/{name}", cwd=self.root, check=False)
        return git("rev-parse", "--short", "HEAD", cwd=self.root).stdout.strip()

    def attempt(self, name: str, brief: str, kind: str, base: dict, apply: bool) -> dict:
        head = git("rev-parse", "HEAD", cwd=self.root).stdout.strip()
        wt = self.worktree(name)
        hidden = [f"!/evals/{c}/" for c in self.cfg.get("holdout", [])]
        if hidden:
            git("sparse-checkout", "set", "--no-cone", "/*", *hidden, cwd=wt)
        cmd = [a.replace("{brief}", brief) for a in self.cfg["agent_cmd"]]
        try:
            r = subprocess.run(cmd, cwd=wt, text=True, capture_output=True, timeout=self.cfg.get("agent_timeout_s", 1800))
            said, usage = read_agent_output(r.stdout)
        except subprocess.TimeoutExpired:
            said, usage = "(stopped at the time limit)", {}
        (self.state / "archive").mkdir(parents=True, exist_ok=True)
        (self.state / "archive" / f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.said.txt").write_text(said[-8000:])
        if hidden:
            git("sparse-checkout", "disable", cwd=wt)
        agent_cost = (usage.get("total_cost_usd") or 0) + sum(
            json.loads(f.read_text()).get("costUsd") or 0 for f in (wt / "evals" / "results").glob("*/aggregate-result.json"))
        self.spent += agent_cost
        changed = git("diff", "--quiet", head, "HEAD", cwd=wt, check=False).returncode != 0
        subject = git("log", "-1", "--format=%s", "HEAD", cwd=wt).stdout.strip() if changed else ""
        cand: dict = {}
        info: dict = {}
        touched = self.tampered(head, wt) if changed else []
        prose = prose_bytes(wt) - prose_bytes(self.root)
        if not changed:
            verdict, why = "no-change", "the agent committed nothing"
        elif touched:
            verdict, why = "tampered", f"changed the referee: {', '.join(touched[:5])}"
        else:
            ok, out = self.gates_pass(wt)
            cap = self.cfg["rule"].get("max_prose_growth_bytes")
            if not ok:
                verdict, why = "failed-gates", out.strip().splitlines()[-1] if out.strip() else "gates failed"
            elif cap is not None and prose > cap:
                verdict, why = "bloated", f"agent-facing prose grew by {prose} bytes (cap {cap})"
            else:
                cand = self.measure(wt)
                verdict, why, info = self.judge(base, cand, kind, wt)
        merged = self.finish(name, verdict, apply, subject, head)
        print(f"{name}: {verdict} ({why})", file=sys.stderr)
        return {"kind": kind, "summary": subject, "verdict": verdict, "why": why, "merged": merged,
                "branch": None if merged or verdict != "accepted" else f"evolve/{name}",
                "baseline": base.get("score"), "score": cand.get("score"),
                "prose_bytes": prose, "mean_change": info.get("mean_change"), "holdout_gap": info.get("holdout_gap"),
                "escalated": info.get("escalated", []),
                "cost_usd": round(agent_cost + (cand.get("cost_usd") or 0) + info.get("bill", {}).get("cost", 0) + self.take_unbilled(), 3)}

    def take_unbilled(self) -> float:
        cost, self.unbilled = self.unbilled, 0.0
        return cost

    def tampered(self, head: str, wt: Path) -> list[str]:
        protected = self.cfg.get("protected", {})
        cases = {str(Path(f).parent) for f in git("ls-tree", "-r", "--name-only", head, cwd=wt).stdout.splitlines()
                 if f.startswith("evals/") and f.endswith("/case.yaml")}
        bad = []
        for line in git("diff", "--name-status", "--no-renames", head, "HEAD", cwd=wt).stdout.splitlines():
            status, path = line.split("\t", 1)
            existing = status != "A"
            if any(fnmatch.fnmatch(path, g) for g in protected.get("always", [])):
                bad.append(path)
            elif existing and (any(fnmatch.fnmatch(path, g) for g in protected.get("existing", []))
                               or any(path.startswith(c + "/") for c in cases)):
                bad.append(path)
        return bad

    def ready_baseline(self) -> dict | None:
        if self.over_budget():
            print(f"budget reached (${self.spent:.2f}); stopping", file=sys.stderr)
            return None
        base = self.baseline()
        if "error" in base:
            print(f"cannot measure the current plugin: {base['error']}", file=sys.stderr)
            return None
        return base

    def brief(self, template: str, **values) -> str:
        eval_cmd = " ".join(shlex.quote(a.replace("{max_cost}", "2")) for a in self.cfg["measure_cmd"])
        return (BRIEFS / template).read_text().format(gates=self.cfg["gates"], minutes=self.cfg.get("agent_timeout_s", 1800) // 60,
                                                      eval_cmd=eval_cmd, **values)

    def history(self, key: str, name: str) -> str:
        tried = [r for r in self.ledger() if r.get("key") == key]
        if not tried:
            return ""
        lines = ["Earlier attempts at this lesson were rejected. Do something different from them:"]
        for r in tried:
            lines.append(f"- {r.get('summary') or '(no commit)'}: {r['verdict']}, {r.get('why', '')}")
        patches = sorted((self.state / "archive").glob(f"{name}-*.patch"))
        if patches:
            lines += ["", "The last attempt's diff:", "```diff", patches[-1].read_text()[:6000], "```"]
        return "\n".join(lines) + "\n\n"

    def learn(self, limit: int, apply: bool) -> list[dict]:
        done = []
        for lesson in self.lessons()[:limit]:
            base = self.ready_baseline()
            if base is None:
                break
            name = f"lesson-{digest(lesson['key'])}"
            evidence = "\n\n".join(f"- ({s['source']}) {s['text']}" for s in lesson["signals"][:8])
            rec = self.attempt(name, self.brief("brief.md", count=len(lesson["signals"]), evidence=evidence, slug=name,
                                                history=self.history(lesson["key"], name)),
                               "lesson", base, apply)
            rec.update(key=lesson["key"], signals=len(lesson["signals"]), sources=sorted({s["source"] for s in lesson["signals"]}),
                       refs=sorted({s["ref"] for s in lesson["signals"] if s["source"] == "issue"}))
            self.record(rec)
            done.append(rec)
        return done

    def prune(self, apply: bool, skill: str | None = None) -> dict | None:
        skills = sorted(p.name for p in (self.root / "skills").iterdir() if (p / "SKILL.md").exists())
        if not skills:
            return None
        if skill is None:
            last = {r["key"]: r["ts"] for r in self.ledger() if r.get("kind") == "prune"}
            cases = " ".join(f.read_text() for f in (self.root / "evals").glob("*/case.yaml"))
            skill = min(skills, key=lambda s: (last.get(f"skill:{s}", ""), s in cases, s))
        base = self.ready_baseline()
        if base is None:
            return None
        rec = self.attempt(f"prune-{skill}", self.brief("retire.md", skill=skill), "prune", base, apply)
        rec["key"] = f"skill:{skill}"
        self.record(rec)
        return rec

    def report(self) -> str:
        rows = self.ledger()
        lines = ["# Evolution ledger", "",
                 "Written by `harness/evolve.py report` from `evolution/ledger.jsonl`. Rules: `evolution/config.json`.", "",
                 "| when | kind | what | verdict | why | eval score before -> after | cost |", "|---|---|---|---|---|---|---:|"]
        for r in rows:
            what = r.get("summary") or r["key"]
            before = "-" if r.get("baseline") is None else f"{r['baseline']:.2f}"
            after = "-" if r.get("score") is None else f"{r['score']:.2f}"
            lines.append(f"| {r['ts'][:10]} | {r['kind']} | {what} | {r['verdict']} | {r.get('why', '')} | {before} -> {after} | ${r.get('cost_usd', 0):.2f} |")
        kept = sum(r["verdict"] == "accepted" for r in rows)
        lines += ["", f"{len(rows)} attempts, {kept} accepted, ${sum(r.get('cost_usd', 0) for r in rows):.2f} spent."]
        return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("harvest")
    sub.add_parser("lessons")
    p = sub.add_parser("teach")
    p.add_argument("text")
    p = sub.add_parser("learn")
    p.add_argument("--limit", type=int, default=1)
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("prune")
    p.add_argument("--skill")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("cycle")
    p.add_argument("--limit", type=int, default=2)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--no-prune", action="store_true")
    sub.add_parser("report")
    args = ap.parse_args(argv)
    ev = Evolution(Path(args.root).resolve())
    if args.cmd == "harvest":
        print(f"{ev.harvest()} new signals in {ev.inbox}")
    elif args.cmd == "teach":
        print(f"queued {ev.teach(args.text)}; it is acted on at the next learn")
    elif args.cmd == "lessons":
        for c in ev.lessons():
            print(f"{len(c['signals'])}x {c['key']}: {c['signals'][0]['text'][:120]!r}")
    elif args.cmd == "learn":
        ev.learn(args.limit, args.apply)
    elif args.cmd == "prune":
        ev.prune(args.apply, args.skill)
    elif args.cmd == "cycle":
        ev.harvest()
        ev.learn(args.limit, args.apply)
        if not args.no_prune:
            ev.prune(args.apply)
    if args.cmd in ("learn", "prune", "cycle", "report"):
        (ev.root / "evolution" / "LEDGER.md").write_text(ev.report())
        print(f"spent ${ev.spent:.2f} this run; ledger in evolution/LEDGER.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
