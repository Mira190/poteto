#!/usr/bin/env python3
"""Mechanical checks for this repo's skills, so the rules live in code, not prose.

- every skills/<name>/SKILL.md has frontmatter with `name` == directory and a `description`
- description <= 300 chars, body <= MAX_LINES lines (skills stay short)
- every `harness/<file>` a skill mentions exists
- every `/skill-name` a skill mentions is a real skill in this repo or an allowed builtin

    python3 harness/check_skills.py [repo]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAX_LINES = 80
MAX_DESC = 300
BUILTINS = {"loop", "schedule", "review", "init", "plugin", "agents", "simplify", "code-review", "security-review", "compact", "clear", "model", "hooks", "permissions"}


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, m.group(2)


def check(repo: Path) -> list[str]:
    errors = []
    skills_dir = repo / "skills"
    names = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.is_dir() else set()
    for name in sorted(names):
        path = skills_dir / name / "SKILL.md"
        if not path.exists():
            errors.append(f"skills/{name}: missing SKILL.md")
            continue
        meta, body = frontmatter(path.read_text())
        where = f"skills/{name}/SKILL.md"
        if meta.get("name") != name:
            errors.append(f"{where}: frontmatter name must be '{name}'")
        desc = meta.get("description", "")
        if not desc:
            errors.append(f"{where}: missing description")
        elif len(desc) > MAX_DESC:
            errors.append(f"{where}: description is {len(desc)} chars, max {MAX_DESC}")
        n = len(body.strip().splitlines())
        if n > MAX_LINES:
            errors.append(f"{where}: body is {n} lines, max {MAX_LINES}. Delete prose or move checks into harness/")
        for ref in re.findall(r"harness/[\w./-]+\.(?:py|sh|json|md)", body):
            if not (repo / ref).exists():
                errors.append(f"{where}: references missing {ref}")
        for ref in re.findall(r"(?<![\w/.`}~-])/([a-z][a-z0-9-]+)(?![\w/-])", body):
            if ref not in names and ref not in BUILTINS:
                errors.append(f"{where}: mentions /{ref}, which is not a skill here")
    return errors


def main() -> int:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    errors = check(repo)
    for e in errors:
        print(e)
    if not errors:
        print("skills ok")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
