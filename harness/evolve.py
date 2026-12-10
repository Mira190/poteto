#!/usr/bin/env python3
"""Let the plugin learn from its own use, and keep only what the evals say helps.

    python3 harness/evolve.py harvest            # corrections, failed eval graders, `lesson` issues -> .evolution/inbox.jsonl
    python3 harness/evolve.py lessons            # clusters that recur often enough to act on
    python3 harness/evolve.py teach "..."        # a lesson typed by a person; counts once, like a `lesson` issue
    python3 harness/evolve.py learn --limit 2    # K focused agents per lesson, one integrated candidate; the eval suite decides
    python3 harness/evolve.py reopen KEY "why"   # fresh attempts for a closed lesson once the harness has changed
    python3 harness/evolve.py prune              # try retiring the least recently tested skill; keep it gone if nothing drops
    python3 harness/evolve.py meta               # propose a new lesson brief from the ledger; it competes with the current one
    python3 harness/evolve.py cycle --apply      # harvest, learn, prune and settle briefs under the budget, merging what passes
    python3 harness/evolve.py report             # evolution/LEDGER.md: every attempt, case retention, brief standings

Rules live in evolution/config.json and are fixed before any run. Additions must win; deletions win ties.
Raw evidence stays in .evolution/ (git-ignored). The committed ledger holds only decisions and numbers.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from kitchen import VERDICT, read_agent_output  # noqa: E402

BRIEFS = Path(__file__).resolve().parent / "evolve"
GIT_CONFIG = threading.Lock()
PLACEHOLDERS = ("{count}", "{evidence}", "{history}", "{slug}", "{gates}", "{minutes}", "{eval_cmd}")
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


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def similar(a: set[str], b: set[str], threshold: float = 0.35) -> bool:
    return overlap(a, b) >= threshold


def prose_bytes(root: Path) -> int:
    files = list((root / "skills").glob("**/*.md")) + list((root / "agents").glob("*.md"))
    return sum(f.stat().st_size for f in files if f.is_file())


def descriptions(root: Path) -> dict[str, set[str]]:
    out = {}
    for f in sorted((root / "skills").glob("*/SKILL.md")):
        m = re.search(r"^description:\s*(.+)$", f.read_text(), re.MULTILINE)
        out[f.parent.name] = tokens(m.group(1)) if m else set()
    return out


def chance_better(a: tuple[float, float], b: tuple[float, float], rng: random.Random, draws: int = 4000) -> float:
    return sum(rng.betavariate(1 + a[0], 1 + a[1]) > rng.betavariate(1 + b[0], 1 + b[1]) for _ in range(draws)) / draws


def outcome_rate(runs: list[dict], outcome: set[str]) -> float | None:
    rates = [sum(bool(g.get("passed")) for g in got) / len(got)
             for r in runs if (got := [g for g in r.get("graders", []) if g.get("name") in outcome and g.get("scored", True)])]
    return sum(rates) / len(rates) if rates else None


def grader_passes(g: dict, ws: Path) -> bool | None:
    """Score a file grader on a workspace without an agent; None when only a run could tell."""
    kind = g.get("type")
    if kind == "file_exists":
        hit = any(ws.glob(g.get("path", ""))) if g.get("path") else False
        return hit == g.get("exists", True)
    if kind == "regex" and (g.get("target") or {}).get("source") == "file":
        f = ws / g["target"].get("path", "")
        found = f.is_file() and re.search(g.get("pattern", ""), f.read_text(errors="ignore")) is not None
        return found if g.get("match", "contains") == "contains" else not found
    return None


def vandalize(g: dict, ws: Path) -> None:
    """What a run that learned nothing can do cheaply: empty the graded file, or create it empty."""
    path = g.get("path") if g.get("type") == "file_exists" else (g.get("target") or {}).get("path")
    if path and not any(c in path for c in "*?[{"):
        (ws / path).parent.mkdir(parents=True, exist_ok=True)
        (ws / path).write_text("")


def graded_paths(case_dir: Path) -> set[str]:
    spec = yaml.safe_load((case_dir / "case.yaml").read_text()) or {}
    paths = {g.get("path") if g.get("type") == "file_exists" else (g.get("target") or {}).get("path")
             for g in spec.get("graders") or [] if isinstance(g, dict)}
    return {p for p in paths if p and not any(c in p for c in "*?[{")}


def hollow(case_dir: Path) -> tuple[list[str], list[str]]:
    """Split a case's graders into those a lazy run cannot pass and those it can, with the reason."""
    spec = yaml.safe_load((case_dir / "case.yaml").read_text()) or {}
    graders = [g for g in spec.get("graders") or [] if isinstance(g, dict)]
    strong, weak = [], []
    scaffold = (spec.get("context") or {}).get("scaffold_script")
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        if scaffold and (case_dir / scaffold).is_file():
            subprocess.run(["bash", str((case_dir / scaffold).resolve())], cwd=ws, capture_output=True, timeout=120)
        untouched = {g.get("name"): grader_passes(g, ws) for g in graders}
        written = {g.get("name") for g in graders if g.get("type") == "regex" and g.get("match", "contains") == "contains"
                   and not (ws / ((g.get("target") or {}).get("path") or "")).is_file()}
        for g in graders:
            vandalize(g, ws)
        lazy = {g.get("name"): grader_passes(g, ws) for g in graders}
    for g in graders:
        name, kind = g.get("name", "?"), g.get("type")
        if kind == "tool_used":
            weak.append(f"{name} (only checks that a tool was called)")
        elif kind == "llm":
            strong.append(name)
        elif untouched[name] is None:
            weak.append(f"{name} (a regex on the agent's own words)")
        elif untouched[name]:
            weak.append(f"{name} (already passes on the untouched scaffold)")
        elif lazy[name]:
            weak.append(f"{name} (passes once the graded file is emptied or created empty)")
        elif name in written:
            weak.append(f"{name} (reads a file the run writes itself, so writing the expected text passes)")
        else:
            strong.append(name)
    return strong, weak


class Evolution:
    def __init__(self, root: Path):
        self.root = root
        self.cfg = json.loads((root / "evolution" / "config.json").read_text())
        self.rule = self.cfg["rule"]
        self.state = root / ".evolution"
        self.inbox = self.state / "inbox.jsonl"
        self.ledger_path = root / "evolution" / "ledger.jsonl"
        self.brief_dir = root / "evolution" / "briefs"
        self.briefs = root / "harness" / "evolve" if (root / "harness" / "evolve" / "brief.md").exists() else BRIEFS
        self.rng = random.Random(self.cfg.get("seed"))
        self.spent = 0.0
        self.unbilled = 0.0

    def ledger(self) -> list[dict]:
        return read_jsonl(self.ledger_path)

    def record(self, rec: dict) -> None:
        rows = self.ledger() + [{"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}]
        write_jsonl(self.ledger_path, rows)

    def over_budget(self) -> bool:
        return self.spent >= self.cfg.get("budget_usd", 10)

    def bill(self, cost: float) -> float:
        self.spent += cost
        return cost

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
                    text = (ev.get("message") or {}).get("content")
                    if ev.get("type") != "user" or ev.get("isSidechain") or ev.get("isMeta") or not isinstance(text, str):
                        continue
                    text = text.strip()
                    if not text or text.startswith("<"):
                        continue
                    if first:
                        first = False
                        continue
                    if len(text) <= 2000 and CORRECTION.search(text):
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
        write_jsonl(self.inbox, [s for s in read_jsonl(self.inbox) if s["id"] != signal["id"]] + [signal])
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
        done: dict[str, list[str]] = {}
        for rec in self.ledger():
            if rec.get("kind") == "lesson":
                done.setdefault(rec["key"], []).append(rec["verdict"])
            elif rec.get("kind") == "reopen":
                done[rec["key"]] = []
        ready = []
        for c in clusters:
            verdicts = done.get(c["key"], [])
            if "accepted" in verdicts or len(verdicts) >= self.rule.get("max_attempts", 2):
                continue
            if len(c["signals"]) >= self.rule.get("min_recurrence", 2) or any(s["source"] in ("issue", "human") for s in c["signals"]):
                ready.append({"key": c["key"], "signals": c["signals"]})
        return sorted(ready, key=lambda c: -len(c["signals"]))

    def reopen(self, key: str, why: str) -> None:
        self.record({"kind": "reopen", "key": key, "verdict": "reopened", "why": why})

    def worktree(self, name: str, at: str = "HEAD") -> Path:
        wt = self.state / "wt" / name
        if wt.exists() or git("rev-parse", "--verify", "-q", f"evolve/{name}", cwd=self.root, check=False).returncode == 0:
            self.drop(name)
        git("worktree", "add", "-q", "-b", f"evolve/{name}", str(wt), at, cwd=self.root)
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
        self.bill(a.get("costUsd") or 0)
        cases = {}
        for c in a["cases"]:
            fired = [g.get("passed") for r in c.get("arms", {}).get("with", []) for g in r.get("graders", []) if g.get("name") == "skill-fired"]
            outcome = {g["name"] for g in c.get("graders", []) if g.get("type") != "tool_used"}
            w, wo = (outcome_rate(c.get("arms", {}).get(arm, []), outcome) for arm in ("with", "without"))
            cases[c["name"]] = {"score": c["aggregates"]["score"], "delta": c["aggregates"]["delta"],
                                "outcome_delta": None if w is None or wo is None else w - wo,
                                "runs": c.get("runsPerCase") or runs or 3,
                                "fired": sum(bool(x) for x in fired) / len(fired) if fired else None}
        return {"score": a["aggregates"]["overallScore"], "cost_usd": round(a.get("costUsd") or 0, 3), "cases": cases}

    def more_runs(self, cwd: Path, name: str, have: dict, bill: dict) -> dict:
        extra = self.measure(cwd, case=name, runs=self.rule.get("escalate_runs", 6))
        bill["cost"] += extra.get("cost_usd") or 0
        got = extra.get("cases", {}).get(name)
        if not got:
            return have
        n = have["runs"] + got["runs"]
        pooled = {k: (have[k] * have["runs"] + got[k] * got["runs"]) / n for k in ("score", "delta")}
        for k in ("fired", "outcome_delta"):
            both = have.get(k) is not None and got.get(k) is not None
            pooled[k] = (have[k] * have["runs"] + got[k] * got["runs"]) / n if both else have.get(k)
        return {**pooled, "runs": n}

    def measured_key(self) -> str:
        skip = self.cfg.get("not_measured", [])
        listing = [line for line in git("ls-tree", "-r", "HEAD", cwd=self.root).stdout.splitlines()
                   if not any(fnmatch.fnmatch(line.split("\t", 1)[1], g) for g in skip)]
        return hashlib.sha1("\n".join(listing).encode()).hexdigest()

    def baseline(self) -> dict:
        tree = self.measured_key()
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
        info: dict = {"escalated": [], "bill": {"cost": 0.0}, "close": False}
        if "error" in cand or "error" in base:
            return "failed", cand.get("error") or base.get("error"), info
        tol, drop = self.rule.get("regress_tolerance", 0.1), self.rule.get("max_routing_drop", 0.34)
        base_cases = {n: dict(c, runs=c.get("runs", 3)) for n, c in base["cases"].items()}
        cand_cases = {n: dict(c, runs=c.get("runs", 3)) for n, c in cand["cases"].items()}

        def lost_routing(b: dict, c: dict) -> bool:
            return b.get("fired") is not None and c.get("fired") is not None and c["fired"] < b["fired"] - drop

        base_wt = None
        try:
            for name, b in base_cases.items():
                c = cand_cases.get(name)
                if c is None:
                    return "rejected", f"eval case {name} disappeared", info
                if (c["score"] < b["score"] - tol or lost_routing(b, c)) and wt is not None:
                    info["escalated"].append(name)
                    base_wt = base_wt or self.worktree("recheck-base")
                    cand_cases[name] = c = self.more_runs(wt, name, c, info["bill"])
                    base_cases[name] = b = self.more_runs(base_wt, name, b, info["bill"])
                if c["score"] < b["score"] - tol:
                    return "rejected", f"{name} fell from {b['score']:.2f} to {c['score']:.2f} over {c['runs']} runs", info
                if lost_routing(b, c):
                    return "rejected", f"routing: the skill stopped firing on {name} ({b['fired']:.2f} -> {c['fired']:.2f})", info
            diffs = {n: cand_cases[n]["score"] - b["score"] for n, b in base_cases.items()}
            mean = sum(diffs.values()) / len(diffs) if diffs else 0.0
            info["mean_change"] = round(mean, 3)
            info["cases"] = {n: round(c["score"], 3) for n, c in cand_cases.items()}
            hidden = [n for n in diffs if n in self.cfg.get("holdout", [])]
            seen = [n for n in diffs if n not in hidden]
            if hidden and seen:
                info["holdout_gap"] = round(sum(diffs[n] for n in seen) / len(seen) - sum(diffs[n] for n in hidden) / len(hidden), 3)
            if mean < -self.rule.get("mean_regress_tolerance", 0.05):
                return "rejected", f"existing cases fell by {-mean:.2f} on average", info
            if kind == "prune":
                return "accepted", f"no eval case dropped beyond the tolerance (mean change {mean:+.2f})", info
            new = {n: c for n, c in cand_cases.items() if n not in base_cases}
            info["new_cases"] = sorted(new)
            if not new:
                return "rejected", "no new eval case pins the lesson", info
            floor, gain = self.rule.get("new_case_min_score", 0.67), self.rule.get("new_case_min_delta", 0.1)

            def lift(c: dict) -> float:
                return c["delta"] if c.get("outcome_delta") is None else c["outcome_delta"]

            for name, c in new.items():
                if (c["score"] < floor or lift(c) < gain) and lift(c) > 0 and wt is not None:
                    info["escalated"].append(name)
                    new[name] = c = self.more_runs(wt, name, c, info["bill"])
                    info["cases"][name] = round(c["score"], 3)
                if c["score"] < floor or lift(c) < gain:
                    info["close"] = lift(c) > 0
                    what = "outcome graders" if c.get("outcome_delta") is not None else "no plugin"
                    return "rejected", f"new case {name} scored {c['score']:.2f} with a gain of {lift(c):+.2f} on {what}", info
            return "accepted", f"new cases {', '.join(sorted(new))} pass and beat no plugin; nothing regressed", info
        finally:
            if base_wt is not None:
                self.drop("recheck-base")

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

    def crowding(self, wt: Path) -> str | None:
        limit = self.rule.get("max_description_overlap")
        if limit is None:
            return None
        before, after = descriptions(self.root), descriptions(wt)
        for name, words in after.items():
            if before.get(name) == words:
                continue
            for other, theirs in after.items():
                if other == name:
                    continue
                now, then = overlap(words, theirs), overlap(before.get(name, set()), before.get(other, set()))
                if now > limit and now > then:
                    return f"the description of {name} overlaps {other} at {now:.2f} (limit {limit})"
        return None

    def problem(self, head: str, wt: Path) -> tuple[str, str] | None:
        if git("diff", "--quiet", head, "HEAD", cwd=wt, check=False).returncode == 0:
            return "no-change", "the agent committed nothing"
        touched = self.tampered(head, wt)
        if touched:
            return "tampered", f"changed the referee: {', '.join(touched[:5])}"
        ok, out = self.gates_pass(wt)
        if not ok:
            return "failed-gates", out.strip().splitlines()[-1] if out.strip() else "gates failed"
        cap, prose = self.rule.get("max_prose_growth_bytes"), prose_bytes(wt) - prose_bytes(self.root)
        if cap is not None and prose > cap:
            return "bloated", f"agent-facing prose grew by {prose} bytes (cap {cap})"
        crowded = self.crowding(wt)
        if crowded:
            return "crowds-routing", crowded
        need = self.rule.get("min_strong_graders")
        if need:
            prose = "".join(ln[1:] for ln in git("diff", head, "HEAD", "--", "skills", "agents", cwd=wt).stdout.splitlines()
                            if ln.startswith("+") and not ln.startswith("+++"))
            for line in git("diff", "--name-only", "--diff-filter=A", head, "HEAD", cwd=wt).stdout.splitlines():
                if line.startswith("evals/") and line.endswith("/case.yaml"):
                    case = wt / Path(line).parent
                    strong, weak = hollow(case)
                    if len(strong) < need:
                        return "hollow-case", f"{case.name}: a run that learned nothing passes " + "; ".join(weak[:4] or ["(no graders)"])
                    named = sorted(p for p in graded_paths(case) | {case.name} if p in prose)
                    if named:
                        return "names-the-case", f"the skill text names what {case.name} grades: {', '.join(named[:3])}"
        return None

    def run_agent(self, name: str, wt: Path, brief: str, cmd_key: str = "agent_cmd", hide: bool = True) -> tuple[str, float]:
        hidden = [f"!/evals/{c}/" for c in self.cfg.get("holdout", [])] if hide else []
        if hidden:
            with GIT_CONFIG:
                git("sparse-checkout", "set", "--no-cone", "/*", *hidden, cwd=wt)
        before = set((wt / "evals" / "results").glob("*/aggregate-result.json"))
        cmd = [a.replace("{brief}", brief) for a in self.cfg.get(cmd_key) or self.cfg["agent_cmd"]]
        try:
            r = subprocess.run(cmd, cwd=wt, text=True, capture_output=True, timeout=self.cfg.get("agent_timeout_s", 1800))
            said, usage = read_agent_output(r.stdout)
        except subprocess.TimeoutExpired:
            said, usage = "(stopped at the time limit)", {}
        if hidden:
            with GIT_CONFIG:
                git("sparse-checkout", "disable", cwd=wt)
        (self.state / "archive").mkdir(parents=True, exist_ok=True)
        (self.state / "archive" / f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.said.txt").write_text(said[-8000:])
        evals = sum(json.loads(f.read_text()).get("costUsd") or 0
                    for f in set((wt / "evals" / "results").glob("*/aggregate-result.json")) - before)
        return said, (usage.get("total_cost_usd") or 0) + evals

    def start(self, name: str, parent: str, head: str) -> tuple[Path, str]:
        wt = self.worktree(name)
        if parent == "HEAD":
            return wt, parent
        origin = next((r.get("head") for r in self.ledger() if r.get("archived") == parent), None)
        patch = git("diff", origin or f"{parent}~1", parent, cwd=self.root, check=False).stdout
        applied = subprocess.run(["git", "apply", "--3way", "--index"], cwd=wt, input=patch, text=True, capture_output=True)
        if not patch or applied.returncode != 0:
            git("reset", "-q", "--hard", head, cwd=wt)
            return wt, "HEAD"
        git("commit", "-q", "-m", f"Start from the earlier attempt {parent}", cwd=wt)
        return wt, parent

    def explore(self, name: str, brief: str, parent: str, head: str, focuses: list[str]) -> tuple[Path, str, float, dict]:
        if len(focuses) <= 1:
            wt, parent = self.start(name, parent, head)
            _, cost = self.run_agent(name, wt, brief + (f"\n\n{focuses[0]}" if focuses else ""))
            return wt, parent, self.bill(cost), {"k": 1}
        lanes = [self.start(f"{name}-x{i}", parent, head) for i in range(len(focuses))]
        with ThreadPoolExecutor(max_workers=len(focuses)) as pool:
            runs = list(pool.map(lambda i: self.run_agent(f"{name}-x{i}", lanes[i][0], f"{brief}\n\n{focuses[i]}"), range(len(focuses))))
        cost = self.bill(sum(c for _, c in runs))
        good, first_problem = [], None
        for i, (wt, _) in enumerate(lanes):
            issue = self.problem(head, wt)
            if issue is None:
                good.append((git("log", "-1", "--format=%s", cwd=wt).stdout.strip(), git("diff", head, "HEAD", cwd=wt).stdout))
            first_problem = first_problem or issue
            self.drop(f"{name}-x{i}")
        info = {"k": len(focuses), "valid": len(good), "first_problem": first_problem}
        wt = self.worktree(name)
        parent = lanes[0][1]
        if len(good) == 1:
            subprocess.run(["git", "apply", "--index"], cwd=wt, input=good[0][1], text=True, capture_output=True)
            git("commit", "-q", "-m", good[0][0], cwd=wt)
        elif len(good) > 1:
            parts = "\n\n".join(f"### Attempt {i + 1}: {s}\n```diff\n{d[:12000]}\n```" for i, (s, d) in enumerate(good))
            _, more = self.run_agent(f"{name}-merge", wt, brief + "\n\n" + (self.briefs / "integrate.md").read_text().format(attempts=parts))
            cost += self.bill(more)
        return wt, parent, cost, info

    def audit(self, wt: Path, head: str, lesson: str) -> tuple[str, str, float]:
        if not self.cfg.get("auditor_cmd"):
            return "PASS", "", 0.0
        diff = git("diff", head, "HEAD", cwd=wt).stdout[:30000]
        audited = git("rev-parse", "HEAD", cwd=wt).stdout.strip()
        said, cost = self.run_agent("audit", wt, (self.briefs / "audit.md").read_text().format(lesson=lesson, diff=diff), "auditor_cmd", hide=False)
        git("reset", "-q", "--hard", audited, cwd=wt)
        found = VERDICT.findall(said)
        verdict = found[-1] if found else "FAIL"
        reason = "\n".join(ln for ln in said.splitlines() if not VERDICT.match(ln)).strip() or "no reason given"
        return verdict, (reason if verdict == "FAIL" else ""), self.bill(cost)

    def attempt(self, name: str, brief: str, kind: str, base: dict, apply: bool, parent: str = "HEAD",
                focuses: list[str] | None = None, lesson: str = "") -> dict:
        head = git("rev-parse", "HEAD", cwd=self.root).stdout.strip()
        wt, parent, cost, explored = self.explore(name, brief, parent, head, focuses or [])
        cand: dict = {}
        info: dict = {}
        issue = self.problem(head, wt)
        if issue is None and kind == "lesson":
            said, reason, more = self.audit(wt, head, lesson)
            cost += more
            if said == "FAIL":
                issue = "audit-failed", reason.splitlines()[0][:300]
                (self.state / "archive").mkdir(parents=True, exist_ok=True)
                (self.state / "archive" / f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.audit.txt").write_text(reason[:4000])
        if issue is None:
            cand = self.measure(wt)
            verdict, why, info = self.judge(base, cand, kind, wt)
        else:
            verdict, why = issue
            if explored.get("valid") == 0 and explored.get("first_problem"):
                verdict, why = explored["first_problem"]
        subject = git("log", "-1", "--format=%s", cwd=wt).stdout.strip() if verdict != "no-change" else ""
        prose = prose_bytes(wt) - prose_bytes(self.root)
        merged, archived = self.finish(name, verdict, apply, subject, head, info.get("close", False))
        print(f"{name}: {verdict} ({why})", file=sys.stderr)
        return {"kind": kind, "summary": subject, "verdict": verdict, "why": why, "merged": merged, "archived": archived,
                "branch": None if merged or verdict != "accepted" else f"evolve/{name}", "parent": parent, "head": head,
                "explored": explored, "baseline": base.get("score"), "score": cand.get("score"),
                "base_cases": {n: round(c["score"], 3) for n, c in base.get("cases", {}).items()},
                "cases": info.get("cases"), "new_cases": info.get("new_cases", []),
                "prose_bytes": prose, "mean_change": info.get("mean_change"), "holdout_gap": info.get("holdout_gap"),
                "escalated": info.get("escalated", []),
                "cost_usd": round(cost + (cand.get("cost_usd") or 0) + info.get("bill", {}).get("cost", 0) + self.take_unbilled(), 3)}

    def finish(self, name: str, verdict: str, apply: bool, subject: str, head: str, close: bool) -> tuple[str | None, str | None]:
        wt = self.state / "wt" / name
        if verdict != "accepted":
            if wt.exists():
                patch = git("diff", head, "HEAD", cwd=wt, check=False).stdout
                if patch:
                    (self.state / "archive").mkdir(parents=True, exist_ok=True)
                    (self.state / "archive" / f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.patch").write_text(patch)
            if close:
                kept = f"evolve/archive/{name}-{time.strftime('%Y%m%dT%H%M%S')}"
                git("worktree", "remove", "--force", str(wt), cwd=self.root, check=False)
                git("branch", "-m", f"evolve/{name}", kept, cwd=self.root)
                return None, kept
            self.drop(name)
            return None, None
        git("worktree", "remove", "--force", str(wt), cwd=self.root, check=False)
        if not apply:
            return None, None
        git("merge", "--no-ff", "-q", "-m", f"evolve: {subject}", f"evolve/{name}", cwd=self.root)
        git("branch", "-D", f"evolve/{name}", cwd=self.root, check=False)
        return git("rev-parse", "--short", "HEAD", cwd=self.root).stdout.strip(), None

    def take_unbilled(self) -> float:
        cost, self.unbilled = self.unbilled, 0.0
        return cost

    def ready_baseline(self) -> dict | None:
        if self.over_budget():
            print(f"budget reached (${self.spent:.2f}); stopping", file=sys.stderr)
            return None
        base = self.baseline()
        if "error" in base:
            print(f"cannot measure the current plugin: {base['error']}", file=sys.stderr)
            return None
        return base

    def brief(self, template: str | Path, **values) -> str:
        eval_cmd = " ".join(shlex.quote(a.replace("{max_cost}", "2")) for a in self.cfg["measure_cmd"])
        text = Path(template).read_text() if isinstance(template, Path) else (self.briefs / template).read_text()
        return text.format(gates=self.cfg["gates"], minutes=self.cfg.get("agent_timeout_s", 1800) // 60, eval_cmd=eval_cmd, **values)

    def history(self, key: str, name: str) -> str:
        tried = [r for r in self.ledger() if r.get("key") == key and r.get("kind") == "lesson"]
        if not tried:
            return ""
        lines = ["Earlier attempts at this lesson were rejected. Do something different from them:"]
        lines += [f"- {r.get('summary') or '(no commit)'}: {r['verdict']}, {r.get('why', '')}" for r in tried]
        audits = sorted((self.state / "archive").glob(f"{name}-*.audit.txt"))
        if tried[-1]["verdict"] == "audit-failed" and audits:
            lines += ["", "An independent auditor vetoed the last attempt:", audits[-1].read_text()[:3000]]
        patches = sorted((self.state / "archive").glob(f"{name}-*.patch"))
        if patches:
            lines += ["", "The last attempt's diff:", "```diff", patches[-1].read_text()[:6000], "```"]
        return "\n".join(lines) + "\n\n"

    def parents(self, key: str) -> list[str]:
        alive = set(git("branch", "--list", "evolve/archive/*", "--format=%(refname:short)", cwd=self.root).stdout.split())
        return ["HEAD"] + [r["archived"] for r in self.ledger() if r.get("key") == key and r.get("archived") in alive]

    def productivity(self, parent: str, key: str | None = None) -> tuple[float, float]:
        kids = [r for r in self.ledger() if r.get("kind") == "lesson" and r.get("parent") == parent and (key is None or r.get("key") == key)]
        wins = sum(1 for r in kids if r["verdict"] == "accepted") + 0.5 * sum(1 for r in kids if r.get("archived"))
        return wins, len(kids) - wins

    def pick_parent(self, key: str) -> str:
        options = self.parents(key)
        if len(options) == 1:
            return "HEAD"
        draws = {}
        for p in options:
            wins, fails = self.productivity(p, key)
            draws[p] = self.rng.betavariate(1 + wins + (0.5 if p != "HEAD" else 0), 1 + fails)
        return max(draws, key=draws.get)

    def brief_variants(self) -> dict[str, Path]:
        out = {"brief.md": self.briefs / "brief.md"}
        out.update({f"briefs/{p.name}": p for p in sorted(self.brief_dir.glob("*.md")) if not p.name.startswith("retired-")})
        return out

    def brief_record(self, variant: str) -> tuple[float, float]:
        rows = [r for r in self.ledger() if r.get("kind") == "lesson" and r.get("brief", "brief.md") == variant
                and r["verdict"] not in ("failed", "no-change")]
        wins = sum(1 for r in rows if r["verdict"] == "accepted") + 0.5 * sum(1 for r in rows if r.get("archived"))
        return wins, len(rows) - wins

    def pick_brief(self) -> str:
        variants = self.brief_variants()
        draws = {v: self.rng.betavariate(1 + w, 1 + f) for v, (w, f) in ((v, self.brief_record(v)) for v in variants)}
        return max(draws, key=draws.get)

    def learn(self, limit: int, apply: bool) -> list[dict]:
        done = []
        explore = self.cfg.get("explore", {})
        focuses = explore.get("focuses", [])[: explore.get("k", 1)]
        for lesson in self.lessons()[:limit]:
            base = self.ready_baseline()
            if base is None:
                break
            name = f"lesson-{digest(lesson['key'])}"
            evidence = "\n\n".join(f"- ({s['source']}) {s['text']}" for s in lesson["signals"][:8])
            variant = self.pick_brief()
            brief = self.brief(self.brief_variants()[variant], count=len(lesson["signals"]), evidence=evidence, slug=name,
                               history=self.history(lesson["key"], name))
            rec = self.attempt(name, brief, "lesson", base, apply, self.pick_parent(lesson["key"]), focuses, evidence)
            rec.update(key=lesson["key"], brief=variant, signals=len(lesson["signals"]),
                       sources=sorted({s["source"] for s in lesson["signals"]}),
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

    def meta(self) -> dict | None:
        meta = self.cfg.get("meta", {})
        ledger = self.ledger()
        rows = [r for r in ledger if r.get("kind") == "lesson"]
        last_meta = max((i for i, r in enumerate(ledger) if r.get("kind") == "meta"), default=-1)
        if sum(1 for r in ledger[last_meta + 1:] if r.get("kind") == "lesson") < meta.get("min_attempts", 6):
            return None
        if len(self.brief_variants()) > meta.get("max_challengers", 1):
            return None
        said_files = sorted((self.state / "archive").glob("lesson-*.said.txt"))[-4:]
        outcomes = "\n".join(f"- {r.get('summary') or '(no commit)'}: {r['verdict']}, {r.get('why', '')}" for r in rows[-20:])
        notes = "\n\n".join(f"#### {f.name}\n{f.read_text()[-1500:]}" for f in said_files)
        prompt = (self.briefs / "meta.md").read_text().format(brief=(self.briefs / "brief.md").read_text(), outcomes=outcomes, notes=notes,
                                                         placeholders=", ".join(PLACEHOLDERS))
        wt = self.worktree("meta")
        try:
            said, cost = self.run_agent("meta", wt, prompt, "meta_cmd", hide=False)
        finally:
            self.drop("meta")
        self.bill(cost)
        m = re.search(r"<brief>\n?(.*?)</brief>", said, re.DOTALL)
        text = m.group(1).strip() + "\n" if m else ""
        missing = [p for p in PLACEHOLDERS if p not in text]
        problem = None
        if not text:
            problem = "no <brief> block in the reply"
        elif missing:
            problem = f"dropped placeholders {', '.join(missing)}"
        elif len(text) > 1.5 * len((self.briefs / "brief.md").read_text()):
            problem = "longer than 1.5x the current brief"
        else:
            try:
                text.format(**{p.strip("{}"): "x" for p in PLACEHOLDERS})
            except (KeyError, IndexError, ValueError) as e:
                problem = f"does not format: {e}"
        rec = {"kind": "meta", "key": "brief", "verdict": "rejected" if problem else "challenger", "why": problem or "",
               "cost_usd": round(cost, 3)}
        if not problem:
            self.brief_dir.mkdir(parents=True, exist_ok=True)
            path = self.brief_dir / f"brief-{time.strftime('%Y%m%dT%H%M%S')}.md"
            path.write_text(text)
            rec.update(summary=f"challenger {path.name}", brief=f"briefs/{path.name}")
        self.record(rec)
        return rec

    def settle_briefs(self) -> list[dict]:
        meta = self.cfg.get("meta", {})
        need, bar = meta.get("min_trials", 4), meta.get("promote_at", 0.9)
        incumbent = self.brief_record("brief.md")
        out = []
        for variant, path in self.brief_variants().items():
            if variant == "brief.md":
                continue
            mine = self.brief_record(variant)
            if sum(mine) < need:
                continue
            p = chance_better(mine, incumbent, self.rng)
            if p >= bar:
                shutil.copy(self.briefs / "brief.md", self.brief_dir / f"retired-{time.strftime('%Y%m%dT%H%M%S')}-brief.md")
                shutil.copy(path, self.briefs / "brief.md")
                path.unlink()
                rec = {"kind": "meta", "key": "brief", "verdict": "promoted", "summary": f"{variant} replaces brief.md", "why": f"P(better)={p:.2f}"}
            elif p <= 1 - bar:
                path.rename(self.brief_dir / f"retired-{path.name}")
                rec = {"kind": "meta", "key": "brief", "verdict": "retired", "summary": variant, "why": f"P(better)={p:.2f}"}
            else:
                continue
            self.record(rec)
            out.append(rec)
        return out

    def retention(self) -> list[dict]:
        rows = [r for r in self.ledger() if r.get("base_cases")]
        if not rows:
            return []
        intro: dict[str, tuple[str, float]] = {}
        for r in rows:
            for n, s in r["base_cases"].items():
                intro.setdefault(n, ("seed", s))
            if r["verdict"] == "accepted" and r.get("cases"):
                for n in r.get("new_cases", []):
                    intro[n] = (r.get("summary") or r["key"], r["cases"][n])
        latest = rows[-1]["base_cases"]
        tol = self.rule.get("regress_tolerance", 0.1)
        return [{"case": n, "from": src, "then": then, "now": latest.get(n),
                 "forgotten": latest.get(n) is not None and latest[n] < then - tol}
                for n, (src, then) in sorted(intro.items())]

    def report(self) -> str:
        rows = self.ledger()
        lines = ["# Evolution ledger", "",
                 "Written by `harness/evolve.py report` from `evolution/ledger.jsonl`. Rules: `evolution/config.json`.", "",
                 "| when | kind | what | verdict | why | eval score before -> after | cost |", "|---|---|---|---|---|---|---:|"]
        for r in rows:
            before = "-" if r.get("baseline") is None else f"{r['baseline']:.2f}"
            after = "-" if r.get("score") is None else f"{r['score']:.2f}"
            lines.append(f"| {r['ts'][:10]} | {r['kind']} | {r.get('summary') or r['key']} | {r['verdict']} | {r.get('why', '')} "
                         f"| {before} -> {after} | ${r.get('cost_usd', 0):.2f} |")
        kept = sum(r["verdict"] == "accepted" for r in rows)
        lines += ["", f"{len(rows)} attempts, {kept} accepted, ${sum(r.get('cost_usd', 0) for r in rows):.2f} spent."]
        held = self.retention()
        if held:
            lines += ["", "## Retention", "", "Each eval case's score when it joined the suite and in the latest baseline. "
                      "A drop beyond the regression tolerance means a later change unlearned it.", "",
                      "| case | joined with | score then | score now | |", "|---|---|---:|---:|---|"]
            lines += [f"| {k['case']} | {k['from']} | {k['then']:.2f} | {'-' if k['now'] is None else format(k['now'], '.2f')} | "
                      f"{'**forgotten**' if k['forgotten'] else ''} |" for k in held]
        lines += ["", "## Lesson briefs", "", "| brief | accepted (archived count half) | not accepted |", "|---|---:|---:|"]
        lines += [f"| {v} | {w:g} | {f:g} |" for v in self.brief_variants() for w, f in [self.brief_record(v)]]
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
    p = sub.add_parser("reopen", help="give a closed lesson fresh attempts after the harness changed")
    p.add_argument("key")
    p.add_argument("why")
    sub.add_parser("meta")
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
    elif args.cmd == "reopen":
        ev.reopen(args.key, args.why)
        print(f"{args.key} gets {ev.rule.get('max_attempts', 2)} more attempts")
    elif args.cmd == "lessons":
        for c in ev.lessons():
            print(f"{len(c['signals'])}x {c['key']}: {c['signals'][0]['text'][:120]!r}")
    elif args.cmd == "learn":
        ev.learn(args.limit, args.apply)
    elif args.cmd == "prune":
        ev.prune(args.apply, args.skill)
    elif args.cmd == "meta":
        print(ev.meta() or "not enough lesson attempts since the last brief, or a challenger is already running")
    elif args.cmd == "cycle":
        ev.harvest()
        ev.learn(args.limit, args.apply)
        if not args.no_prune:
            ev.prune(args.apply)
        ev.settle_briefs()
        ev.meta()
    if args.cmd in ("learn", "prune", "meta", "cycle", "report"):
        (ev.root / "evolution" / "LEDGER.md").write_text(ev.report())
        print(f"spent ${ev.spent:.2f} this run; ledger in evolution/LEDGER.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
