import json
import os
import sys
import time
from pathlib import Path


def take(var, default):
    seq = os.environ.get(var)
    if not seq:
        return float(default)
    counter = Path(os.environ["FAKE_COUNTER"]) / var
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    values = seq.split(",")
    return float(values[min(n, len(values) - 1)])


args = sys.argv[1:]
only = args[args.index("--case") + 1] if "--case" in args else None
runs = int(args[args.index("--runs") + 1]) if "--runs" in args else 3
candidate = any(Path("evals").glob("lesson-*"))
cases = []
for d in sorted(Path("evals").iterdir()):
    if not (d / "case.yaml").exists() or (only and d.name != only):
        continue
    if d.name.startswith("lesson-"):
        score, delta = take("FAKE_NEW_SCORE", 1), take("FAKE_NEW_DELTA", 0.5)
    elif candidate and d.name == "old" and os.environ.get("FAKE_OLD_SEQ"):
        score, delta = take("FAKE_OLD_SEQ", 0.9), 0.2
    else:
        needs = os.environ.get("FAKE_NEEDS_SKILL")
        score, delta = (0.3 if needs and not Path("skills", needs).exists() else 0.9), 0.2
    fired = True
    if candidate and d.name == "old" and os.environ.get("FAKE_FIRED_SEQ"):
        fired = take("FAKE_FIRED_SEQ", 1) > 0.5
    arms = {"with": [{"graders": [{"name": "skill-fired", "passed": fired}]} for _ in range(runs)], "without": [{"graders": []} for _ in range(runs)]}
    graders = [{"name": "skill-fired", "type": "tool_used"}]
    if d.name.startswith("lesson-") and os.environ.get("FAKE_OUTCOME"):
        rates = [float(x) for x in os.environ["FAKE_OUTCOME"].split(",")]
        graders.append({"name": "result", "type": "regex"})
        for arm, rate in zip(("with", "without"), rates, strict=True):
            for i, r in enumerate(arms[arm]):
                r["graders"].append({"name": "result", "passed": i < round(rate * runs)})
    cases.append({"name": d.name, "runsPerCase": runs, "aggregates": {"score": score, "delta": delta}, "arms": arms, "graders": graders})
out = Path("evals/results", f"r{time.time_ns()}")
out.mkdir(parents=True)
total = sum(c["aggregates"]["score"] for c in cases) / len(cases)
(out / "aggregate-result.json").write_text(json.dumps({"costUsd": 1.0, "cases": cases, "aggregates": {"overallScore": total}}))
