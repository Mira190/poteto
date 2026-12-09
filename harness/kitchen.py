#!/usr/bin/env python3
"""kitchen: a minimal, harness-agnostic agent PR line you own as code.

Rebuilt from first principles in @poteto's talks and posts (Sep-Dec 2026):

  throughput = parallelism x trust      trust comes from the environment, not from reading diffs
  inner loop before outer loop          one agent's loop must produce non-slop before you fan out
  gates are run by the harness          never ask an agent whether the tests passed
  one owner per ticket, fresh context   each worker gets its own worktree and a clean brief
  one fresh verifier per PR             PASS / PASS+NOTES / FAIL, proven by running things
  taste a sample, not every dish        humans sample verified branches
  every correction becomes a check      corrections are logged and tracked until encoded

    python3 harness/kitchen.py init                       write kitchen.json + kitchen/tickets/
    python3 harness/kitchen.py run [--only ID] [-j N]     worker -> gates -> verifier, per ticket
    python3 harness/kitchen.py lint                       every ticket has a title, Done when and Evidence bullets
    python3 harness/kitchen.py status                     latest state of every ticket
    python3 harness/kitchen.py sample [N]                 pick verified branches for a human taste
    python3 harness/kitchen.py correct "agent did X"      log a correction to encode later
    python3 harness/kitchen.py encoded ID "lint rule Y"   mark a correction as turned into a check
    python3 harness/kitchen.py stats                      throughput, verdicts, reverts, corrections
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent / "kitchen"

DEFAULT_CONFIG = {
    "trunk": "main",
    "branch_prefix": "kitchen/",
    "tickets_dir": "kitchen/tickets",
    "state_dir": ".kitchen",
    "gates": ["python3 harness/check_skills.py ."],
    "worker_cmd": ["claude", "-p", "--output-format", "json", "--permission-mode", "acceptEdits",
                   "--allowedTools", "Bash", "--", "{brief}"],
    "verifier_cmd": ["claude", "-p", "--output-format", "json", "--permission-mode", "acceptEdits",
                     "--allowedTools", "Bash", "--disallowedTools", "Edit,Write,NotebookEdit", "--", "{brief}"],
    "max_attempts": 3,
    "parallel": 3,
    "timeout_s": 3600,
    "push": False,
}

LOCK = threading.Lock()
TICKET_SECTIONS = ("## Done when", "## Evidence")


def lint_ticket(text: str) -> list[str]:
    errors = []
    if not re.search(r"^# \S", text, re.MULTILINE):
        errors.append("missing a '# Title' line")
    for heading in TICKET_SECTIONS:
        m = re.search(rf"^{re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL | re.IGNORECASE)
        if not m:
            errors.append(f"missing '{heading}' section")
        elif not re.search(r"^\s*[-*]\s+\S", m.group(1), re.MULTILINE):
            errors.append(f"'{heading}' needs at least one '- ' bullet with an observable outcome")
    return errors


VERDICT = re.compile(r"^\s*VERDICT:\s*(PASS\+NOTES|PASS|FAIL)\s*$", re.MULTILINE)
COST = re.compile(r"cost=\$(\d+(?:\.\d+)?)")


def tail(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"[{len(text) - limit} earlier characters cut]\n" + text[-limit:]


def read_agent_output(stdout: str) -> tuple[str, dict]:
    try:
        obj = json.loads(stdout)
    except ValueError:
        return stdout, {}
    if not isinstance(obj, dict) or "result" not in obj:
        return stdout, {}
    usage = {k: obj[k] for k in ("total_cost_usd", "num_turns") if isinstance(obj.get(k), (int, float))}
    return str(obj.get("result") or ""), usage


def usage_note(usage: dict) -> str:
    parts = []
    if "total_cost_usd" in usage:
        parts.append(f"cost=${usage['total_cost_usd']:.4f}")
    if "num_turns" in usage:
        parts.append(f"turns={usage['num_turns']}")
    return " ".join(parts)


class Kitchen:
    def __init__(self, root: Path, cfg: dict):
        self.root = root
        self.cfg = {**DEFAULT_CONFIG, **cfg}
        self.state = root / self.cfg["state_dir"]
        self.state.mkdir(exist_ok=True)
        self.ledger = self.state / "ledger.tsv"
        self.corrections = self.state / "corrections.tsv"

    def git(self, *args, cwd=None, check=True) -> str:
        if args and args[0] == "worktree":
            with LOCK:
                return subprocess.run(["git", *args], cwd=cwd or self.root, check=check, text=True, capture_output=True).stdout.strip()
        return subprocess.run(["git", *args], cwd=cwd or self.root, check=check, text=True, capture_output=True).stdout.strip()

    def log(self, ticket: str, attempt: int, stage: str, result: str, detail: str = "") -> None:
        with LOCK, self.ledger.open("a") as f:
            new = f.tell() == 0
            if new:
                f.write("time\tticket\tattempt\tstage\tresult\tdetail\n")
            detail = detail.replace("\t", " ").replace("\n", " ")[:300]
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{ticket}\t{attempt}\t{stage}\t{result}\t{detail}\n")

    def tickets(self) -> dict[str, Path]:
        d = self.root / self.cfg["tickets_dir"]
        return {p.stem: p for p in sorted(d.glob("*.md"))} if d.is_dir() else {}

    def agent(self, cmd: list[str], brief: str, cwd: Path, out: Path) -> tuple[int | str, str, dict]:
        argv = [part.replace("{brief}", brief) for part in cmd]
        try:
            r = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=self.cfg["timeout_s"])
            text, usage = read_agent_output(r.stdout)
            rc = r.returncode
            out.write_text(r.stdout + ("\n" + r.stderr if r.stderr else ""))
            return rc, text + ("\n" + r.stderr if r.stderr else ""), usage
        except subprocess.TimeoutExpired:
            out.write_text(f"stopped by the harness after {self.cfg['timeout_s']}s")
            return "timeout", "", {}

    def gates(self, cwd: Path) -> tuple[bool, str]:
        report = []
        for gate in self.cfg["gates"]:
            r = subprocess.run(["bash", "-lc", gate], cwd=cwd, text=True, capture_output=True, timeout=self.cfg["timeout_s"])
            report.append(f"$ {gate}\n(exit {r.returncode})\n{tail(r.stdout + r.stderr, 3000)}")
            if r.returncode != 0:
                return False, "\n".join(report)
        return True, "\n".join(report)

    def cook(self, tid: str, path: Path) -> str:
        ticket = path.read_text()
        problems = lint_ticket(ticket)
        if problems:
            self.log(tid, 0, "ticket", "INVALID", "; ".join(problems))
            return "INVALID"
        branch = self.cfg["branch_prefix"] + tid
        base = self.git("rev-parse", self.cfg["trunk"])
        feedback = ""
        for attempt in range(1, self.cfg["max_attempts"] + 1):
            run = self.state / "runs" / tid / f"attempt-{attempt}"
            evidence = run / "evidence"
            evidence.mkdir(parents=True, exist_ok=True)
            wt = self.state / "worktrees" / f"{tid}-{attempt}"
            self.git("worktree", "remove", "--force", str(wt), check=False)
            self.git("worktree", "add", "-B", branch, str(wt), base)
            try:
                minutes = max(1, round(self.cfg["timeout_s"] / 60))
                brief = (HERE / "worker.md").read_text().format(ticket=ticket, feedback=feedback, evidence_dir=evidence,
                                                                 minutes=minutes)
                rc, _, usage = self.agent(self.cfg["worker_cmd"], brief, wt, run / "worker.txt")
                stopped = (f"The previous attempt was stopped at the {minutes}-minute limit and its worktree was "
                           "discarded; aim for a smaller first commit.\n") if rc == "timeout" else ""
                if self.git("status", "--porcelain", cwd=wt):
                    self.git("add", "-A", cwd=wt)
                    self.git("-c", "user.name=kitchen", "-c", "user.email=kitchen@localhost", "commit", "-q", "-m",
                             f"wip({tid}): uncommitted worker output", cwd=wt)
                head = self.git("rev-parse", "HEAD", cwd=wt)
                if head == base:
                    self.log(tid, attempt, "worker", "TIMEOUT" if stopped else "NO_CHANGE", f"rc={rc} {usage_note(usage)}".strip())
                    feedback = stopped + "Previous attempt produced no commit. If the ticket is wrong, explain why in EVIDENCE.md."
                    continue
                self.log(tid, attempt, "worker", "TIMEOUT" if stopped else "DONE", f"rc={rc} head={head[:10]} {usage_note(usage)}".strip())
                ok, gate_report = self.gates(wt)
                (run / "gates.txt").write_text(gate_report)
                self.log(tid, attempt, "gates", "PASS" if ok else "FAIL")
                if not ok:
                    feedback = stopped + f"A previous attempt failed the repo gates. Fix the cause, not the check:\n{tail(gate_report, 4000)}"
                    continue
                vbrief = (HERE / "verifier.md").read_text().format(ticket=ticket, base=base[:12], evidence_dir=evidence,
                                                                     gates="\n".join(self.cfg["gates"]))
                before = self.git("status", "--porcelain", "--untracked-files=no", cwd=wt)
                vrc, vtext, vusage = self.agent(self.cfg["verifier_cmd"], vbrief, wt, run / "verifier.txt")
                if self.git("rev-parse", "HEAD", cwd=wt) != head or self.git("status", "--porcelain", "--untracked-files=no", cwd=wt) != before:
                    self.log(tid, attempt, "verifier", "TAMPERED", "verifier changed the checkout")
                    feedback = "The verifier session modified code; rerunning with a fresh worker."
                    continue
                found = VERDICT.findall(vtext)
                verdict = found[-1] if found else ("TIMEOUT" if vrc == "timeout" else "NO_VERDICT")
                self.log(tid, attempt, "verifier", verdict, f"rc={vrc} {usage_note(vusage)}".strip())
                if verdict.startswith("PASS"):
                    if self.cfg["push"]:
                        self.git("push", "-u", "origin", branch, cwd=wt, check=False)
                    self.log(tid, attempt, "ticket", "READY", branch)
                    return verdict
                if found:
                    feedback = stopped + f"A fresh verifier rejected the previous attempt:\n{tail(vtext, 4000)}"
                else:
                    feedback = stopped + ("The previous attempt passed the gates, but the verifier ended without a verdict "
                                          f"(exit {vrc}), so the change is unproven. Make the evidence in EVIDENCE.md easy "
                                          "to reproduce.")
            finally:
                self.git("worktree", "remove", "--force", str(wt), check=False)
        self.log(tid, self.cfg["max_attempts"], "ticket", "STUCK", "needs a human or a better environment")
        return "STUCK"

    def rows(self) -> list[dict]:
        if not self.ledger.exists():
            return []
        lines = self.ledger.read_text().splitlines()
        head = lines[0].split("\t")
        return [dict(zip(head, l.split("\t"), strict=False)) for l in lines[1:] if l]

    def latest(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for r in self.rows():
            if r["stage"] == "ticket" or r["ticket"] not in out or out[r["ticket"]]["stage"] != "ticket":
                out[r["ticket"]] = r
        return out


def load(root: Path) -> Kitchen:
    path = root / "kitchen.json"
    cfg = json.loads(path.read_text()) if path.exists() else {}
    return Kitchen(root, cfg)


def repo_root() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], text=True, capture_output=True)
    return Path(out.stdout.strip()) if out.returncode == 0 else Path.cwd()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    r = sub.add_parser("run")
    r.add_argument("--only", action="append")
    r.add_argument("-j", type=int)
    sub.add_parser("status")
    sub.add_parser("lint")
    s = sub.add_parser("sample")
    s.add_argument("n", nargs="?", type=int, default=3)
    c = sub.add_parser("correct")
    c.add_argument("text")
    e = sub.add_parser("encoded")
    e.add_argument("id")
    e.add_argument("check")
    sub.add_parser("stats")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else repo_root()

    if args.cmd == "init":
        cfg = root / "kitchen.json"
        if not cfg.exists():
            cfg.write_text(json.dumps({k: DEFAULT_CONFIG[k] for k in ("trunk", "gates", "worker_cmd", "verifier_cmd", "max_attempts", "parallel", "push")}, indent=2) + "\n")
        (root / DEFAULT_CONFIG["tickets_dir"]).mkdir(parents=True, exist_ok=True)
        example = root / DEFAULT_CONFIG["tickets_dir"] / "example.md.txt"
        example.write_text((HERE / "ticket.example.md").read_text())
        print(f"wrote {cfg} and {example.parent}/ . Edit gates first: the line is only as good as its checks.")
        return 0

    k = load(root)
    if args.cmd == "lint":
        bad = 0
        for p in k.tickets().values():
            for problem in lint_ticket(p.read_text()):
                print(f"{p.relative_to(root)}: {problem}")
                bad += 1
        print("tickets ok" if not bad else f"{bad} problem(s)")
        return 1 if bad else 0

    if args.cmd == "run":
        tickets = k.tickets()
        done = {t for t, r in k.latest().items() if r["stage"] == "ticket" and r["result"] == "READY"}
        todo = [(t, p) for t, p in tickets.items() if (not args.only or t in args.only) and t not in done]
        if not todo:
            print("nothing to cook")
            return 0
        with ThreadPoolExecutor(max_workers=args.j or k.cfg["parallel"]) as pool:
            results = dict(zip([t for t, _ in todo], pool.map(lambda tp: k.cook(*tp), todo), strict=False))
        for t, v in results.items():
            print(f"{t}: {v}")
        return 0 if all(v.startswith("PASS") for v in results.values()) else 1

    if args.cmd == "status":
        for t in sorted(set(k.tickets()) | set(k.latest())):
            r = k.latest().get(t)
            print(f"{t}: " + (f"{r['stage']} {r['result']} (attempt {r['attempt']}) {r['detail']}" if r else "queued"))
        return 0

    if args.cmd == "sample":
        ready = [t for t, r in k.latest().items() if r["result"] == "READY"]
        for t in random.sample(ready, min(args.n, len(ready))):
            print(f"{k.cfg['branch_prefix']}{t}  evidence: {k.cfg['state_dir']}/runs/{t}/")
        return 0

    if args.cmd == "correct":
        new = not k.corrections.exists()
        with k.corrections.open("a") as f:
            if new:
                f.write("id\ttime\tstatus\tmistake\tcheck\n")
            cid = f"c{int(time.time())}"
            f.write(f"{cid}\t{time.strftime('%Y-%m-%d')}\topen\t{args.text}\t\n")
        print(f"{cid} logged. Encode it with /make-it-impossible, then: kitchen.py encoded {cid} \"<the check>\"")
        return 0

    if args.cmd == "encoded":
        lines = k.corrections.read_text().splitlines() if k.corrections.exists() else []
        hit = False
        for i, line in enumerate(lines):
            parts = line.split("\t")
            if parts[0] == args.id:
                parts[2], parts[4] = "encoded", args.check
                lines[i] = "\t".join(parts)
                hit = True
        k.corrections.write_text("\n".join(lines) + "\n")
        return 0 if hit else 1

    if args.cmd == "stats":
        latest = k.latest()
        ready = sum(r["result"] == "READY" for r in latest.values())
        stuck = sum(r["result"] == "STUCK" for r in latest.values())
        verdicts = [r["result"] for r in k.rows() if r["stage"] == "verifier"]
        first_try = sum(1 for r in latest.values() if r["result"] == "READY" and r["attempt"] == "1")
        spend = sum(float(m.group(1)) for r in k.rows() for m in [COST.search(r.get("detail", ""))] if m)
        trunk = k.cfg["trunk"]
        landed = k.git("log", trunk, "--oneline", f"--grep=^Merge.*{k.cfg['branch_prefix']}", check=False).splitlines()
        reverts = k.git("log", trunk, "--oneline", "--grep=^Revert", check=False).splitlines()
        corr = [l.split("\t") for l in (k.corrections.read_text().splitlines()[1:] if k.corrections.exists() else []) if l]
        enc = sum(c[2] == "encoded" for c in corr)
        print(f"tickets ready {ready}, stuck {stuck}, first-try ready {first_try}")
        if spend:
            per = f"${spend / ready:.2f} per ready ticket" if ready else "no ready tickets yet"
            print(f"agent spend ${spend:.2f} across all attempts, {per}")
        print("verifier verdicts: " + ", ".join(f"{v} {verdicts.count(v)}" for v in sorted(set(verdicts))))
        print(f"kitchen merges on {trunk}: {len(landed)}, reverts on {trunk}: {len(reverts)}")
        print(f"corrections encoded as checks: {enc}/{len(corr)}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
