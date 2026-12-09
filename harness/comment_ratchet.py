#!/usr/bin/env python3
"""Comment ratchet: the comment count per file may only go down.

Turns "ban most comments" into a CI check you can adopt today without
deleting everything in one PR (Matt Pocock's ratchet, @poteto's weedkiller).

    python3 harness/comment_ratchet.py check  [repo] [--baseline .comment-baseline.json]
    python3 harness/comment_ratchet.py update [repo]     # lower the baseline after a cleanup

Lines containing `KEEP:` are exempt, and so are files matching a glob in
.comment-ratchet-ignore (fixtures whose comments are test data). (browser quirks, decision records that
truly belong next to the code). New files start at zero allowed comments.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

LINE = {".py": "#", ".sh": "#", ".rb": "#", ".toml": None, ".yml": None, ".yaml": None,
        ".js": "//", ".jsx": "//", ".ts": "//", ".tsx": "//", ".mjs": "//", ".cjs": "//",
        ".go": "//", ".rs": "//", ".java": "//", ".kt": "//", ".swift": "//", ".c": "//", ".cc": "//", ".cpp": "//", ".h": "//", ".cs": "//"}
BLOCK = {"//": (r"/\*", r"\*/")}
EXEMPT = re.compile(r"KEEP:|eslint-disable|@ts-expect-error|noqa|type:\s*ignore|#!|SPDX-License|pragma|nolint|biome-ignore")


def count_comments(text: str, marker: str) -> int:
    n = 0
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        if in_block:
            if not EXEMPT.search(s):
                n += 1
            if re.search(BLOCK[marker][1], s):
                in_block = False
            continue
        if marker in BLOCK and re.match(BLOCK[marker][0], s):
            if not EXEMPT.search(s):
                n += 1
            in_block = not re.search(BLOCK[marker][1], s[2:])
            continue
        if s.startswith(marker) and not EXEMPT.search(s):
            n += 1
    return n


def tracked(repo: Path) -> list[str]:
    try:
        return subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=repo, capture_output=True, text=True, check=True).stdout.splitlines()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [str(p.relative_to(repo)) for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts]


def ignored(repo: Path) -> list[str]:
    path = repo / ".comment-ratchet-ignore"
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")]


def measure(repo: Path) -> dict[str, int]:
    counts = {}
    skip = ignored(repo)
    for rel in tracked(repo):
        if any(fnmatch.fnmatch(rel, g) for g in skip):
            continue
        marker = LINE.get(Path(rel).suffix)
        if not marker:
            continue
        try:
            n = count_comments((repo / rel).read_text(errors="ignore"), marker)
        except OSError:
            continue
        if n:
            counts[rel] = n
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["check", "update"])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--baseline", default=".comment-baseline.json")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    path = repo / args.baseline
    now = measure(repo)
    if args.mode == "update":
        old = json.loads(path.read_text()) if path.exists() else None
        new = {f: min(n, old.get(f, n)) for f, n in now.items()} if old is not None else now
        path.write_text(json.dumps(dict(sorted(new.items())), indent=1) + "\n")
        print(f"baseline: {sum(new.values())} comments in {len(new)} files")
        return 0
    base = json.loads(path.read_text()) if path.exists() else {}
    grown = {f: (base.get(f, 0), n) for f, n in now.items() if n > base.get(f, 0)}
    for f, (was, isnow) in sorted(grown.items()):
        print(f"{f}: {was} -> {isnow} comments. Encode the constraint in a name, type, lint or test instead, "
              f"or mark a comment that must stay with KEEP: <reason>.")
    shrunk = sum(base.values()) - sum(now.values())
    if not grown and shrunk > 0:
        print(f"ok, {shrunk} fewer comments than the baseline; run `update` to lock it in")
    return 1 if grown else 0


if __name__ == "__main__":
    sys.exit(main())
