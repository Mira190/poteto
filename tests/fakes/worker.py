import os
import subprocess
import sys

brief = sys.argv[1]
mode = os.environ.get("FAKE_WORKER", "good")
retrying = "failed the repo gates" in brief
good = mode == "good" or (mode == "fix-on-retry" and retrying)
with open("feature.txt", "w") as f:
    f.write("ok\n" if good else "broken\n")
subprocess.run(["git", "add", "-A"], check=True)
subprocess.run(["git", "-c", "user.name=w", "-c", "user.email=w@w", "commit", "-q", "-m", "feat(x): add feature"], check=True)
print("done")
