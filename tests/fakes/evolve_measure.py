import json
import os
import time
from pathlib import Path

cases = []
for d in sorted(Path("evals").iterdir()):
    if not (d / "case.yaml").exists():
        continue
    if d.name.startswith("lesson-"):
        score, delta = float(os.environ.get("FAKE_NEW_SCORE", "1")), float(os.environ.get("FAKE_NEW_DELTA", "0.5"))
    else:
        needs = os.environ.get("FAKE_NEEDS_SKILL")
        score, delta = (0.3 if needs and not Path("skills", needs).exists() else 0.9), 0.2
    cases.append({"name": d.name, "aggregates": {"score": score, "delta": delta}, "arms": {"with": []}})
out = Path("evals/results", f"r{time.time_ns()}")
out.mkdir(parents=True)
total = sum(c["aggregates"]["score"] for c in cases) / len(cases)
(out / "aggregate-result.json").write_text(json.dumps({"costUsd": 1.0, "cases": cases, "aggregates": {"overallScore": total}}))
