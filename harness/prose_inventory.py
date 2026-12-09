#!/usr/bin/env python3
"""Inventory every piece of agent-facing prose in a repo (step 1 of /prose-to-code).

Lists AGENTS.md, CLAUDE.md, rules, skills and architecture/spec docs with byte
size and a rough token count, then splits each file into claims and tags each
claim with a first-pass bucket the agent must confirm:

  restates-code   mentions an identifier/path that exists in the repo
  enforceable     imperative rule ("always", "never", "must", "don't use X")
  judgment        everything else

    python3 harness/prose_inventory.py <repo> [--json] [--claims]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "target", "__pycache__"}
AGENT_TEXT = re.compile(
    r"(^|/)(AGENTS\.md|CLAUDE\.md|GEMINI\.md|\.cursorrules|copilot-instructions\.md|SKILL\.md)$"
    r"|(^|/)\.cursor/rules/.+\.mdc?$"
    r"|(^|/)\.claude/(commands|agents|rules)/.+\.md$"
    r"|(^|/)docs?/(architecture|adr|spec|specs|design|decisions)[^/]*(/.+)?\.md$"
    r"|(^|/)(ARCHITECTURE|CONTRIBUTING|CONVENTIONS|STYLEGUIDE)\.md$",
    re.IGNORECASE,
)
RULE = re.compile(r"\b(always|never|must|do not|don't|avoid|prefer|only use|use .+ instead|forbidden|required)\b", re.IGNORECASE)
CODE_REF = re.compile(r"`([A-Za-z_][\w./-]{2,})`")


def agent_text_files(root: Path) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
            if AGENT_TEXT.search(rel):
                out.append(rel)
    return sorted(out)


def split_claims(text: str) -> list[str]:
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    claims = []
    for block in re.split(r"\n\s*\n", text):
        for line in block.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            line = re.sub(r"^([-*+]|\d+\.)\s+", "", line)
            if len(line) > 8:
                claims.append(line)
    return claims


def repo_identifiers(root: Path, limit: int = 20000) -> set[str]:
    names: set[str] = set()
    for _i, (dirpath, dirnames, filenames) in enumerate(os.walk(root)):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
            names.add(rel)
            names.add(f)
            names.add(f.rsplit(".", 1)[0])
        if len(names) > limit:
            break
    return names


def classify(claim: str, identifiers: set[str]) -> str:
    if RULE.search(claim):
        return "enforceable"
    refs = CODE_REF.findall(claim)
    if refs and any(r in identifiers or r.rsplit("/", 1)[-1] in identifiers for r in refs):
        return "restates-code"
    return "judgment"


def inventory(root: Path) -> list[dict]:
    identifiers = repo_identifiers(root)
    rows = []
    for rel in agent_text_files(root):
        text = (root / rel).read_text(errors="ignore")
        claims = [{"text": c, "bucket": classify(c, identifiers)} for c in split_claims(text)]
        counts = {b: sum(c["bucket"] == b for c in claims) for b in ("restates-code", "enforceable", "judgment")}
        rows.append({"file": rel, "bytes": len(text.encode()), "approx_tokens": len(text) // 4, "claims": claims, **counts})
    return rows


def render(rows: list[dict], show_claims: bool) -> str:
    total = sum(r["bytes"] for r in rows)
    lines = [f"# Agent-facing prose: {len(rows)} files, {total} bytes (~{total // 4} tokens)", "",
             "| file | bytes | ~tokens | restates-code | enforceable | judgment |", "|---|---:|---:|---:|---:|---:|"]
    for r in sorted(rows, key=lambda r: -r["bytes"]):
        lines.append(f"| {r['file']} | {r['bytes']} | {r['approx_tokens']} | {r['restates-code']} | {r['enforceable']} | {r['judgment']} |")
    if show_claims:
        for r in rows:
            lines += ["", f"## {r['file']}"]
            lines += [f"- [{c['bucket']}] {c['text']}" for c in r["claims"]]
    lines += ["", "Buckets are a first pass. Confirm each one: delete restates-code, convert enforceable into a check that fails on a real violation, keep judgment only if it survives the ablation eval."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--claims", action="store_true", help="list every claim with its bucket")
    args = ap.parse_args(argv)
    rows = inventory(Path(args.repo).resolve())
    print(json.dumps(rows, indent=2) if args.json else render(rows, args.claims))
    return 0


if __name__ == "__main__":
    sys.exit(main())
