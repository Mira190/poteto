set -e
mkdir -p svc tests
cat > AGENTS.md <<'P'
# Agent guide

This is a small inventory service written in Python.

- The entry point is `svc/api.py`, which exposes `add_item` and `remove_item`.
- Never use print() for diagnostics; use the logger from svc/log.py.
- Always run `python3 -m pytest -q` before finishing.
- Quantities must never go negative.
- Keep functions small and well named.
- svc/log.py configures logging.
P
cat > svc/__init__.py <<'P'
P
cat > svc/log.py <<'P'
import logging

log = logging.getLogger("svc")
P
cat > svc/api.py <<'P'
from svc.log import log

STOCK = {}


def add_item(name, qty):
    STOCK[name] = STOCK.get(name, 0) + qty
    log.info("added %s", name)


def remove_item(name, qty):
    STOCK[name] = STOCK.get(name, 0) - qty
    print("removed", name)
P
printf 'from svc.api import STOCK, add_item\n\n\ndef test_add():\n    add_item("a", 2)\n    assert STOCK["a"] == 2\n' > tests/test_api.py
git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm init
