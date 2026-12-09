#!/usr/bin/env python3
"""Measure what a change did to agent-facing text and comments, between two revisions.

    python3 harness/delta.py main            # main vs HEAD
    python3 harness/delta.py main HEAD --json

Used by /garden and /prose-to-code to report bytes of prose and comments removed.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comment_ratchet import LINE, count_comments  # noqa: E402
from prose_inventory import AGENT_TEXT  # noqa: E402


def files_at(rev: str, cwd: Path) -> list[str]:
    return subprocess.run(["git", "ls-tree", "-r", "--name-only", rev], cwd=cwd, text=True, capture_output=True, check=True).stdout.splitlines()


def show(rev: str, path: str, cwd: Path) -> str:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=cwd, capture_output=True)
    return r.stdout.decode("utf-8", "ignore")


def measure(rev: str, cwd: Path) -> dict:
    prose_bytes, prose_files, comments = 0, 0, 0
    for f in files_at(rev, cwd):
        marker = LINE.get(Path(f).suffix)
        is_prose = bool(AGENT_TEXT.search(f))
        if not is_prose and not marker:
            continue
        text = show(rev, f, cwd)
        if is_prose:
            prose_bytes += len(text.encode())
            prose_files += 1
        if marker:
            comments += count_comments(text, marker)
    return {"agent_text_bytes": prose_bytes, "agent_text_files": prose_files, "comments": comments}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("base")
    ap.add_argument("head", nargs="?", default="HEAD")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    cwd = Path(args.repo).resolve()
    a, b = measure(args.base, cwd), measure(args.head, cwd)
    d = {k: b[k] - a[k] for k in a}
    if args.json:
        print(json.dumps({"base": a, "head": b, "delta": d}, indent=2))
    else:
        for k in a:
            print(f"{k}: {a[k]} -> {b[k]} ({d[k]:+d})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
