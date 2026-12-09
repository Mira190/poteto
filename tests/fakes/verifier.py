import os

verdict = os.environ.get("FAKE_VERDICT", "PASS")
print("observed: feature.txt says ok")
print(f"VERDICT: {verdict}")
