import json
import os

verdict = os.environ.get("FAKE_VERDICT", "PASS")
if os.environ.get("FAKE_VERDICT_ONCE") and os.path.exists(os.environ["FAKE_VERDICT_ONCE"]):
    verdict = "PASS"
elif os.environ.get("FAKE_VERDICT_ONCE"):
    open(os.environ["FAKE_VERDICT_ONCE"], "w").close()
text = "observed: feature.txt says ok" + ("" if verdict == "NONE" else f"\nVERDICT: {verdict}")
if os.environ.get("FAKE_JSON"):
    print(json.dumps({"type": "result", "result": text, "total_cost_usd": 0.1, "num_turns": 2}))
else:
    print(text)
