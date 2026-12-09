#!/usr/bin/env python3
"""Prove a check catches a real past mistake before you trust it.

Snapshots the working tree (uncommitted and untracked files included) into two
throwaway worktrees, or into two plain copies when the repo's .git is read-only
(a sandboxed agent). In the "bug" tree the mistake is reintroduced; everything
else, including your new lint rule or test, stays as it is now. The check must
fail on the bug tree and pass on the snapshot.

    python3 harness/prove_check.py --check "npm run lint" --fix <sha> --paths src/db.ts
    python3 harness/prove_check.py --check "pytest -q tests/test_x.py" --patch bug.diff
    python3 harness/prove_check.py --check "pytest -q" --inject 'svc/api.py::print("debug")'
    python3 harness/prove_check.py ... --expect 'use db\\.tx\\(\\)'   # failure output must name the fix

Exit 0 = PROVEN, 1 = NOT PROVEN, 2 = usage or setup error.
"""
from __future__ import annotations

import argparse
import filecmp
import os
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


class SetupError(Exception):
    pass


def snapshot(repo: Path, tmp: Path) -> str:
    env = {**os.environ, "GIT_INDEX_FILE": str(tmp / "index")}
    run = lambda *a: subprocess.run(["git", *a], cwd=repo, env=env, text=True, capture_output=True, check=True).stdout.strip()  # noqa: E731
    run("read-tree", "HEAD")
    run("add", "-A")
    tree = run("write-tree")
    return run("-c", "user.name=prove", "-c", "user.email=prove@localhost", "commit-tree", tree, "-p", "HEAD", "-m", "snapshot")


def copy_trees(repo: Path, good: Path, bad: Path) -> None:
    for dest in (good, bad):
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(repo, dest, symlinks=True)


def trees_differ(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=[".git"])
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return True
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    return bool(mismatch or errors) or any(trees_differ(a / d, b / d) for d in cmp.common_dirs)


def inject(tree: Path, spec: str) -> str | None:
    if "::" not in spec:
        return f"--inject needs PATH::TEXT, got {spec!r}"
    rel, text = spec.split("::", 1)
    target = tree / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = target.read_text() if target.exists() else ""
    target.write_text(existing + ("" if existing.endswith("\n") or not existing else "\n") + text + "\n")
    return None


def prove(repo: Path, check: str, fix: str | None, paths: list[str], patch: Path | None, expect: str | None, timeout: int,
          injects: list[str] | None = None) -> tuple[bool, list[str]]:
    lines: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="prove-"))
    good, bad = tmp / "good", tmp / "bad"
    try:
        try:
            base = snapshot(repo, tmp)
            for wt in (good, bad):
                git("worktree", "add", "--detach", str(wt), base, cwd=repo)
        except (subprocess.CalledProcessError, OSError) as e:
            detail = (getattr(e, "stderr", "") or str(e)).strip()[:200]
            try:
                copy_trees(repo, good, bad)
            except OSError as copy_error:
                lines.append(f"cannot build scratch worktrees ({detail}) or copies ({copy_error}) here; likely a read-only sandbox.")
                lines.append("Prove it by hand instead: reintroduce the violation with your edit tool, run the check and show it fail, revert, run it again and show it pass.")
                raise SetupError("\n".join(lines)) from e
            lines.append(f"scratch worktrees unavailable ({detail}); proved on plain copies in {tmp}")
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
        for spec in injects or []:
            problem = inject(bad, spec)
            if problem:
                lines.append(problem)
                return False, lines
        if not trees_differ(good, bad):
            lines.append("bug tree is identical to HEAD; nothing was reintroduced")
            return False, lines
        bad_rc, bad_out = run_check(check, bad, timeout)
        good_rc, good_out = run_check(check, good, timeout)
        fails_on_bug = bad_rc != 0
        passes_on_head = good_rc == 0
        names_fix = expect is None or re.search(expect, bad_out) is not None
        lines.append(f"on reintroduced bug: exit {bad_rc} ({'fails, good' if fails_on_bug else 'PASSES, so it would not have caught it'})")
        lines.append(f"on current tree:     exit {good_rc} ({'passes, good' if passes_on_head else 'FAILS on current code'})")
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
    ap.add_argument("--inject", action="append", default=[], help="PATH::TEXT, append a violating line to PATH in the bug tree")
    ap.add_argument("--expect", help="regex the failing output must contain (the fix it names)")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args(argv)
    if not args.fix and not args.patch and not args.inject:
        ap.error("give --fix <sha> [--paths ...], --patch <file>, or --inject PATH::TEXT")
    repo = Path(git("rev-parse", "--show-toplevel", cwd=Path(args.repo)).stdout.strip())
    try:
        ok, lines = prove(repo, args.check, args.fix, args.paths, args.patch, args.expect, args.timeout, args.inject)
    except SetupError as e:
        print(f"{e}\nSETUP FAILED")
        return 2
    print("\n".join(lines))
    print("PROVEN" if ok else "NOT PROVEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
