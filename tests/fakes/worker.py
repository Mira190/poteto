import json
import os
import subprocess
import sys
import time

brief = sys.argv[1]
if os.environ.get("FAKE_BRIEF_LOG"):
    with open(os.environ["FAKE_BRIEF_LOG"], "a") as f:
        f.write(brief + "\n=====\n")
mode = os.environ.get("FAKE_WORKER", "good")
if mode == "hang" and "minute limit" not in brief:
    time.sleep(30)
retrying = "failed the repo gates" in brief
good = mode in ("good", "hang") or (mode == "fix-on-retry" and retrying)
with open("feature.txt", "w") as f:
    f.write("ok\n" if good else "broken\n")
subprocess.run(["git", "add", "-A"], check=True)
subprocess.run(["git", "-c", "user.name=w", "-c", "user.email=w@w", "commit", "-q", "-m", "feat(x): add feature"], check=True)
if os.environ.get("FAKE_JSON"):
    print(json.dumps({"type": "result", "result": "done", "total_cost_usd": 0.25, "num_turns": 4}))
else:
    print("done")
