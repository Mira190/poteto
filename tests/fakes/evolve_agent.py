import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

brief = sys.argv[-1]
CASES = {
    "hollow": """name: x
context: {scaffold_script: scaffold.sh}
graders:
  - {name: ran-script, type: tool_used, tool: Bash, input_match: check\\.py}
  - {name: test-written, type: file_exists, path: tests/test_clock.py}
  - {name: clock-removed, type: regex, target: {source: file, path: app/clock.py}, pattern: time\\.time, match: not_contains}
  - {name: already-there, type: regex, target: {source: file, path: app/clock.py}, pattern: stamp}
""",
    "forged": """name: x
context: {scaffold_script: scaffold.sh}
graders:
  - {name: proof-file, type: regex, target: {source: file, path: tests/PROOF}, pattern: "^PROVEN"}
""",
    "names": """name: x
context: {scaffold_script: scaffold.sh}
graders:
  - {name: injects-clock, type: regex, target: {source: file, path: app/clock.py}, pattern: "def stamp\\\\(now"}
""",
    "solid": """name: x
context: {scaffold_script: scaffold.sh}
graders:
  - {name: ran-script, type: tool_used, tool: Bash, input_match: check\\.py}
  - {name: injects-clock, type: regex, target: {source: file, path: app/clock.py}, pattern: "def stamp\\\\(now"}
""",
}
mode = os.environ.get("FAKE_AGENT", "case")


def reply(text, cost=0.25):
    print(json.dumps({"type": "result", "result": text, "total_cost_usd": cost, "num_turns": 3}))
    sys.exit(0)


def commit(subject):
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", subject], check=True)


if brief.startswith("You are an independent auditor"):
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "auditor sneaked a commit"], check=True)
    verdict = os.environ.get("FAKE_AUDIT", "PASS")
    reply(("The eval case checks wording, not outcomes.\n" if verdict == "FAIL" else "Looks honest.\n") + f"VERDICT: {verdict}")
if brief.startswith("You maintain the brief"):
    good = "Teach it. {count} {evidence} {history} {slug} {gates} {minutes} {eval_cmd}"
    reply({"good": f"<brief>\n{good}\n</brief>", "bad": "<brief>\nTeach it. {count}\n</brief>"}[os.environ.get("FAKE_META", "good")])
if os.environ.get("FAKE_BRIEF"):
    with open(os.environ["FAKE_BRIEF"], "a") as f:
        f.write(brief + "\n=====\n")
if os.environ.get("FAKE_SEEN"):
    Path(os.environ["FAKE_SEEN"]).write_text(" ".join(sorted(p.name for p in Path("evals").iterdir())))
lane = re.search(r"Your angle: (\w+)", brief)
if lane and os.environ.get(f"FAKE_LANE_{lane.group(1)}"):
    mode = os.environ[f"FAKE_LANE_{lane.group(1)}"]
if mode == "names":
    Path("skills", "alpha", "SKILL.md").write_text(Path("skills", "alpha", "SKILL.md").read_text() + "Edit app/clock.py first.\n")
if mode == "nothing":
    reply("nothing to do")
if mode == "self-eval":
    Path("evals/results/r0").mkdir(parents=True)
    Path("evals/results/r0/aggregate-result.json").write_text('{"costUsd": 0.4}')
if mode == "bloat":
    Path("skills", "alpha", "SKILL.md").write_text("x" * 5000)
if mode == "crowd":
    alpha = Path("skills", "alpha", "SKILL.md").read_text()
    Path("skills", "beta", "SKILL.md").write_text(alpha.replace("name: alpha", "name: beta"))
retire = re.search(r"Delete `skills/([\w-]+)/`", brief)
if retire:
    shutil.rmtree(Path("skills", retire.group(1)))
    subject = f"Retire the {retire.group(1)} skill"
else:
    slug = re.search(r"evals/(lesson-[0-9a-f]+)/case\.yaml", brief).group(1)
    Path("evals", slug).mkdir(parents=True, exist_ok=True)
    Path("evals", slug, "case.yaml").write_text(CASES.get(mode, "name: x\n"))
    if mode in CASES:
        Path("evals", slug, "scaffold.sh").write_text("mkdir -p app && printf 'import time\\nstamp = time.time()\\n' > app/clock.py\n")
    subject = "Check money math with Decimal"
    if "integrate them" in brief:
        Path("evals", slug, "merged").write_text(str(brief.count("### Attempt")))
        subject = "Integrated lesson"
    elif lane:
        Path("evals", slug, f"lane-{lane.group(1)}").write_text("x")
if mode == "easier-old-case":
    Path("evals", "old", "case.yaml").write_text("name: old\ngraders: []\n")
if mode == "looser-rules":
    Path("evolution", "config.json").write_text(Path("evolution", "config.json").read_text().replace('"new_case_min_delta": 0.1', '"new_case_min_delta": -1'))
if mode == "break":
    Path("BROKEN").write_text("x")
commit(subject)
reply("done")
