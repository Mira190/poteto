#!/usr/bin/env python3
"""Determinism-ladder scanner.

Scores a repository against the seven layers @poteto listed on 2026-12-07
("the best factories are the ones you build yourself with your own code"):
codebase shape, static analysis, testing, formal methods, runtime,
feedback loop, agent judgment. Every finding is file evidence, never a guess.

    python3 harness/ladder.py <repo> [--json]
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "target", "__pycache__", ".next", "vendor"}
MAX_FILES = 20000


@dataclass
class Check:
    layer: str
    name: str
    files: tuple[str, ...] = ()
    deps: tuple[str, ...] = ()
    content: tuple[tuple[str, str], ...] = ()
    hint: str = ""


@dataclass
class Result:
    layer: str
    name: str
    found: bool
    evidence: list[str] = field(default_factory=list)
    hint: str = ""


LAYERS = [
    "1 codebase shape",
    "2 static analysis",
    "3 testing",
    "4 formal methods",
    "5 runtime",
    "6 feedback loop",
    "7 agent judgment",
]

CHECKS: list[Check] = [
    Check(LAYERS[0], "strict types",
          content=(("tsconfig*.json", r'"strict"\s*:\s*true'), ("pyproject.toml", r"strict\s*=\s*true"),
                   ("mypy.ini", r"strict\s*=\s*(True|true)"), ("pyrightconfig.json", r'"strict"')),
          files=("go.mod", "Cargo.toml"),
          hint="Turn on strict type checking; make illegal states unrepresentable."),
    Check(LAYERS[0], "codemod tooling",
          deps=("jscodeshift", "ts-morph", "@ast-grep/cli", "libcst", "bowler", "comby"),
          files=("sgconfig.yml", "codemods/*", "**/codemods/*"),
          hint="Use syntax-tree codemods (ast-grep, ts-morph, libcst) for repo-wide changes, not find-and-replace."),
    Check(LAYERS[1], "linter",
          files=("eslint.config.*", ".eslintrc*", "biome.json*", "ruff.toml", ".ruff.toml", ".golangci.y*ml", "clippy.toml", "oxlintrc.json", ".oxlintrc.json"),
          content=(("pyproject.toml", r"\[tool\.ruff"),),
          deps=("eslint", "@biomejs/biome", "oxlint", "ruff"),
          hint="Add a linter; every repeated review comment becomes a custom rule whose error names the fix."),
    Check(LAYERS[1], "custom lint rules",
          files=("eslint-rules/*", "**/eslint-plugin-*/*", "lint-rules/*", "**/lint/rules/*", "rules/*.yml", ".semgrep*", "sgconfig.yml"),
          hint="Write repo-specific lint rules (ast-grep / semgrep / eslint plugin)."),
    Check(LAYERS[1], "formatter",
          files=(".prettierrc*", "prettier.config.*", "biome.json*", "rustfmt.toml", ".editorconfig"),
          deps=("prettier", "black", "@biomejs/biome"),
          content=(("pyproject.toml", r"\[tool\.(black|ruff\.format)"),),
          hint="Pin a formatter so diffs only carry meaning."),
    Check(LAYERS[1], "architecture / import boundaries",
          files=(".dependency-cruiser*", "importlinter*", ".importlinter", "nx.json"),
          deps=("dependency-cruiser", "eslint-plugin-boundaries", "import-linter", "@nx/enforce-module-boundaries"),
          content=(("pyproject.toml", r"\[tool\.importlinter"),),
          hint="Enforce module boundaries in CI (dependency-cruiser, import-linter)."),
    Check(LAYERS[1], "dead code detection",
          files=("knip.json", "knip.config.*", ".vulture*"),
          deps=("knip", "ts-prune", "vulture", "unimported"),
          hint="Detect dead code and unused exports so agents cannot copy the wrong pattern."),
    Check(LAYERS[2], "tests",
          files=("**/*.test.*", "**/*.spec.*", "**/test_*.py", "**/*_test.go", "tests/*", "test/*", "__tests__/*"),
          hint="Prefer integration and e2e tests that check behavior."),
    Check(LAYERS[2], "e2e / integration",
          files=("playwright.config.*", "cypress.config.*", "e2e/*", "**/e2e/*", "tests/integration/*"),
          deps=("@playwright/test", "playwright", "cypress"),
          hint="Drive the real app end to end; agents need a way to see their work run."),
    Check(LAYERS[2], "snapshot / golden",
          files=("**/__snapshots__/*", "**/*.snap", "**/golden/*", "**/testdata/*.golden"),
          deps=("syrupy", "insta"),
          hint="Add snapshot/golden tests for outputs that are easier to eyeball than assert."),
    Check(LAYERS[2], "property-based / fuzzing",
          deps=("fast-check", "hypothesis", "proptest", "quickcheck", "jqwik", "atheris", "cargo-fuzz"),
          files=("fuzz/*", "**/fuzz/*"),
          content=(("**/*_test.go", r"func Fuzz"),),
          hint="Turn every bug ever fixed into a property test."),
    Check(LAYERS[2], "mutation testing",
          files=("stryker.conf.*", "stryker.config.*", ".mutmut*", "mutants.toml"),
          deps=("@stryker-mutator/core", "mutmut", "cosmic-ray", "cargo-mutants"),
          hint="Mutation testing tells you whether the tests would catch a bug at all."),
    Check(LAYERS[3], "model checking / proofs / SMT",
          files=("**/*.tla", "**/*.cfg.tla", "**/*.lean", "lakefile.*", "**/*.v", "**/*.dfy", "**/*.als"),
          deps=("z3-solver", "z3", "crosshair-tool", "icontract", "deal"),
          hint="Model the state machines that caused real bugs (TLA+, Lean, Z3) and replay a past bug against the model."),
    Check(LAYERS[4], "runtime assertions / invariants",
          content=(("**/*.ts", r"\binvariant\("), ("**/*.tsx", r"\binvariant\("), ("**/*.rs", r"debug_assert!"),
                   ("**/*.py", r"^\s*assert .+, "), ("**/*.go", r"\binvariant\(")),
          deps=("tiny-invariant", "invariant"),
          hint="Assert invariants at runtime so violations fail loudly."),
    Check(LAYERS[4], "deterministic simulation / record-replay",
          deps=("antithesis", "madsim", "turmoil", "@replayio/replay"),
          files=("**/simulation/*", "**/sim/*", "**/replay/*"),
          hint="Deterministic simulation testing or record/replay for concurrency bugs."),
    Check(LAYERS[4], "observability / flags",
          deps=("@opentelemetry/api", "opentelemetry-api", "@sentry/node", "@sentry/browser", "sentry-sdk", "launchdarkly-node-server-sdk", "posthog-node", "posthog-js", "@vercel/flags", "flags", "unleash-client"),
          hint="Tracing plus feature flags/canaries so production tells you what actually happens."),
    Check(LAYERS[5], "CI gates",
          files=(".github/workflows/*", ".gitlab-ci.yml", ".circleci/config.yml", "buildkite.yml", ".buildkite/*", "azure-pipelines.yml"),
          hint="Every check above must gate merges in CI."),
    Check(LAYERS[5], "hermetic / reproducible env",
          files=("flake.nix", "devbox.json", "Dockerfile", ".devcontainer/*", "mise.toml", ".tool-versions", "WORKSPACE", "MODULE.bazel", "uv.lock", "pnpm-lock.yaml", "package-lock.json", "Cargo.lock", "poetry.lock", "go.sum", "bun.lock", "bun.lockb"),
          hint="Pin toolchains and lockfiles so an agent's run matches CI."),
    Check(LAYERS[5], "evals",
          files=("evals/*", "**/evals/*", "eval/*", "promptfooconfig.*", "**/*.eval.*", "harness/ablation.py"),
          deps=("promptfoo", "braintrust", "inspect-ai", "autoevals"),
          hint="Eval the agent-facing text you keep (see /prose-to-code)."),
    Check(LAYERS[6], "agent-facing text",
          files=("AGENTS.md", "CLAUDE.md", "**/AGENTS.md", "**/CLAUDE.md", ".cursor/rules/*", ".cursorrules", "**/SKILL.md", ".github/copilot-instructions.md"),
          hint="Keep only judgment no tool can decide, and eval it."),
]


def iter_files(root: Path):
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root)
            yield rel.replace(os.sep, "/")
            count += 1
            if count >= MAX_FILES:
                return


def match(rel: str, pattern: str) -> bool:
    if fnmatch.fnmatch(rel, pattern):
        return True
    if pattern.startswith("**/"):
        return fnmatch.fnmatch(rel, pattern[3:]) or fnmatch.fnmatch(rel, "*/" + pattern[3:])
    return False


def collect_deps(root: Path, files: list[str]) -> dict[str, str]:
    deps: dict[str, str] = {}
    for rel in files:
        name = rel.rsplit("/", 1)[-1]
        path = root / rel
        try:
            if name == "package.json":
                data = json.loads(path.read_text(errors="ignore"))
                for key in ("dependencies", "devDependencies", "peerDependencies"):
                    for dep in (data.get(key) or {}):
                        deps.setdefault(dep, rel)
            elif name in ("pyproject.toml", "Cargo.toml", "go.mod", "Gemfile", "build.gradle", "pom.xml") or (name.startswith("requirements") and name.endswith(".txt")):
                text = path.read_text(errors="ignore").lower()
                for token in set(re.findall(r"[a-z0-9@_./-]+", text)):
                    deps.setdefault(token, rel)
        except (OSError, ValueError):
            continue
    return deps


def scan(root: Path) -> list[Result]:
    files = list(iter_files(root))
    deps = collect_deps(root, files)
    results = []
    for check in CHECKS:
        evidence: list[str] = []
        for pattern in check.files:
            evidence += [f for f in files if match(f, pattern)][:3]
        for dep in check.deps:
            if dep.lower() in deps or dep in deps:
                evidence.append(f"dep {dep} ({deps.get(dep) or deps.get(dep.lower())})")
        for pattern, regex in check.content:
            rx = re.compile(regex, re.MULTILINE)
            for f in [f for f in files if match(f, pattern)][:200]:
                try:
                    if rx.search((root / f).read_text(errors="ignore")):
                        evidence.append(f"{f} ~ /{regex}/")
                        break
                except OSError:
                    continue
        evidence = list(dict.fromkeys(evidence))[:5]
        results.append(Result(check.layer, check.name, bool(evidence), evidence, check.hint))
    return results


def render(results: list[Result]) -> str:
    lines = ["# Determinism ladder", ""]
    for layer in LAYERS:
        rows = [r for r in results if r.layer == layer]
        have = sum(r.found for r in rows)
        lines.append(f"## {layer}  ({have}/{len(rows)})")
        for r in rows:
            mark = "x" if r.found else " "
            detail = "; ".join(r.evidence) if r.found else r.hint
            lines.append(f"- [{mark}] {r.name}: {detail}")
        lines.append("")
    gaps = [r for r in results if not r.found and r.layer != LAYERS[6]]
    if gaps:
        lines.append("## Lowest missing rungs (climb these first)")
        for r in gaps[:3]:
            lines.append(f"- {r.layer} / {r.name}: {r.hint}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.repo).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    results = scan(root)
    if args.json:
        print(json.dumps([r.__dict__ for r in results], indent=2))
    else:
        print(render(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
