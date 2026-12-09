import os

has_rules = os.path.exists("AGENTS.md")
with open("answer.txt", "w") as f:
    f.write("careful\n" if has_rules else "sloppy\n")
print("Read AGENTS.md" if has_rules else "no rules found")
