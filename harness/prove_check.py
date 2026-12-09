#!/usr/bin/env python3
"""Prove a check catches a real past mistake before you trust it.

Builds two throwaway worktrees from HEAD. In the "bug" tree, the given source
paths are restored to how they were just before the fix commit; everything
else (including your new lint rule or test) stays at HEAD. The check must fail
on the bug tree and pass on HEAD.

    python3 harness/prove_check.py --check "npm run lint" --fix <sha> --paths src/db.ts
    python3 harness/prove_check.py --check "pytest -q tests/test_x.py" --patch bug.diff
    python3 harness/prove_check.py ... --expect 'use db\\.tx\\(\\)'   # failure output must name the fix

Exit 0 = PROVEN, 1 = NOT PROVEN, 2 = usage or setup error.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def git(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=check)


def run_check(cmd: str, cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        r = subprocess.run(["bash", "-lc", cmd], cwd=cwd, text=True, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def prove(repo: Path, check: str, fix: str | None, paths: list[str], patch: Path | None, expect: str | None, timeout: int) -> tuple[bool, list[str]]:
    lines: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="prove-"))
    good, bad = tmp / "good", tmp / "bad"
    try:
        for wt in (good, bad):
            git("worktree", "add", "--detach", str(wt), "HEAD", cwd=repo)
        if fix:
            if not paths:
                paths = [p for p in git("diff", "--name-only", f"{fix}^", fix, cwd=repo).stdout.splitlines()]
                lines.append("no --paths given; restoring every file the fix touched, which may also remove the check")
            for p in paths:
                r = git("checkout", f"{fix}^", "--", p, cwd=bad, check=False)
                if r.returncode != 0:
                    git("rm", "-q", "--ignore-unmatch", "--", p, cwd=bad, check=False)
        if patch:
            r = git("apply", str(patch.resolve()), cwd=bad, check=False)
            if r.returncode != 0:
                lines.append(f"patch does not apply to HEAD: {r.stderr.strip()}")
                return False, lines
        if not git("status", "--porcelain", cwd=bad).stdout.strip():
            lines.append("bug tree is identical to HEAD; nothing was reintroduced")
            return False, lines
        bad_rc, bad_out = run_check(check, bad, timeout)
        good_rc, good_out = run_check(check, good, timeout)
        fails_on_bug = bad_rc != 0
        passes_on_head = good_rc == 0
        names_fix = expect is None or re.search(expect, bad_out) is not None
        lines.append(f"on reintroduced bug: exit {bad_rc} ({'fails, good' if fails_on_bug else 'PASSES, so it would not have caught it'})")
        lines.append(f"on HEAD:             exit {good_rc} ({'passes, good' if passes_on_head else 'FAILS on current code'})")
        if expect is not None:
            lines.append(f"failure names the fix /{expect}/: {'yes' if names_fix else 'NO'}")
        lines.append("--- check output on bug tree (tail) ---")
        lines.append(bad_out[-1500:].rstrip())
        return fails_on_bug and passes_on_head and names_fix, lines
    finally:
        for wt in (good, bad):
            git("worktree", "remove", "--force", str(wt), cwd=repo, check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", required=True, help="shell command; nonzero exit means the check fired")
    ap.add_argument("--fix", help="commit that fixed the past mistake")
    ap.add_argument("--paths", nargs="*", default=[], help="source paths to restore to just before --fix")
    ap.add_argument("--patch", type=Path, help="diff that reintroduces the mistake on top of HEAD")
    ap.add_argument("--expect", help="regex the failing output must contain (the fix it names)")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args(argv)
    if not args.fix and not args.patch:
        ap.error("give --fix <sha> [--paths ...] or --patch <file>")
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path(args.repo)).stdout.strip())
    ok, lines = prove(repo, args.check, args.fix, args.paths, args.patch, args.expect, args.timeout)
    print("\n".join(lines))
    print("PROVEN" if ok else "NOT PROVEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
