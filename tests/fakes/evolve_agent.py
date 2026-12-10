import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

brief = sys.argv[-1]
mode = os.environ.get("FAKE_AGENT", "case")
if mode == "nothing":
    sys.exit(0)
if os.environ.get("FAKE_BRIEF"):
    Path(os.environ["FAKE_BRIEF"]).write_text(brief)
if os.environ.get("FAKE_SEEN"):
    Path(os.environ["FAKE_SEEN"]).write_text(" ".join(sorted(p.name for p in Path("evals").iterdir())))
if mode == "self-eval":
    Path("evals/results/r0").mkdir(parents=True)
    Path("evals/results/r0/aggregate-result.json").write_text('{"costUsd": 0.4}')
if mode == "bloat":
    Path("skills", "alpha", "SKILL.md").write_text("x" * 5000)
retire = re.search(r"Delete `skills/([\w-]+)/`", brief)
if retire:
    shutil.rmtree(Path("skills", retire.group(1)))
    subject = f"Retire the {retire.group(1)} skill"
else:
    slug = re.search(r"evals/(lesson-[0-9a-f]+)/case\.yaml", brief).group(1)
    Path("evals", slug).mkdir(parents=True, exist_ok=True)
    Path("evals", slug, "case.yaml").write_text("name: x\n")
    subject = "Check money math with Decimal"
if mode == "easier-old-case":
    Path("evals", "old", "case.yaml").write_text("name: old\ngraders: []\n")
if mode == "looser-rules":
    Path("evolution", "config.json").write_text(Path("evolution", "config.json").read_text().replace('"new_case_min_delta": 0.1', '"new_case_min_delta": -1'))
if mode == "break":
    Path("BROKEN").write_text("x")
subprocess.run(["git", "add", "-A"], check=True)
subprocess.run(["git", "commit", "-q", "-m", subject], check=True)
print('{"type":"result","result":"done","total_cost_usd":0.25,"num_turns":3}')
